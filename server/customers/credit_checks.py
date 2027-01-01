"""Run with the restricted shop_app login against isolated CI fixtures."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

from audit.models import AuditEvent
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .credit import create_customer, resolve_customer
from .models import Customer


class CustomerTests(TestCase):
    def test_retry_is_scoped_and_audited_once(self) -> None:
        key = uuid4()
        self.assertEqual(create_customer(OWNER, FIRST, key, "Market"), key)
        self.assertEqual(create_customer(OWNER, FIRST, key, "Market"), key)
        with self.assertRaises(RequestConflict):
            create_customer(OWNER, FIRST, key, "Changed")
        with self.assertRaises(RequestConflict):
            create_customer(OWNER, THIRD, key, "Market")
        with self.assertRaises(ShopNotVisible):
            create_customer(OTHER, FIRST, key, "Market")
        with self.assertRaises(PermissionError):
            create_customer(STAFF, FIRST, key, "Market")
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            events = AuditEvent.objects.filter(shop_id=FIRST, action="MANAGE_CREDIT")
            self.assertEqual(events.filter(subject_id=key, reason="CREATED").count(), 1)
            self.assertTrue(events.filter(reason="ROLE_DENIED").exists())
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE):
            self.assertFalse(Customer.objects.filter(pk=key).exists())
        with shop_scope(OWNER, THIRD, Action.VIEW_SHOP):
            self.assertFalse(Customer.objects.filter(pk=key).exists())
        self.assertFalse(Customer.objects.exists())

    def test_only_the_current_shop_owner_can_resolve_a_credit_reference(self) -> None:
        key = create_customer(OWNER, FIRST, uuid4(), "Counter 1")
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            self.assertEqual(resolve_customer(actor, key).pk, key)
            with self.assertRaises(ValueError):
                resolve_customer(actor, UUID(int=1))
            with self.assertRaises(ShopNotVisible):
                resolve_customer(actor, uuid4())
        with self.assertRaises(ShopNotVisible):
            resolve_customer(actor, key)
        with shop_scope(OWNER, THIRD, Action.RECORD_SALE) as other:
            for member in (other, actor):
                with self.assertRaises(ShopNotVisible):
                    resolve_customer(member, key)
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE) as staff:
            with self.assertRaises(PermissionError):
                resolve_customer(staff, key)
            with self.assertRaises(ShopNotVisible):
                resolve_customer(actor, key)

    def test_concurrent_retries(self) -> None:
        key = uuid4()
        barrier = Barrier(2, timeout=10)

        def save() -> UUID:
            try:
                barrier.wait()
                return create_customer(OWNER, FIRST, key, "Depot")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(save) for _ in range(2)]
            self.assertEqual([t.result(timeout=15) for t in tasks], [key, key])
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(
                AuditEvent.objects.filter(shop_id=FIRST, subject_id=key).count(), 1
            )

    def test_direct_writes_require_selected_owner_and_matching_actor(self) -> None:
        key = create_customer(OWNER, FIRST, uuid4(), "Tea")
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE) as attendant:
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                Customer.objects.create(
                    id=uuid4(), shop_id=FIRST, actor=attendant, label="X"
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
        with shop_scope(OWNER, FIRST, Action.MANAGE_CREDIT) as owner:
            for shop, actor in ((THIRD, owner), (FIRST, attendant)):
                with (
                    self.assertRaises(ProgrammingError) as denied,
                    transaction.atomic(),
                ):
                    Customer.objects.create(
                        id=uuid4(), shop_id=shop, actor=actor, label="X"
                    )
                self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Customer.objects.filter(pk=key).update(label="Changed")
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Customer.objects.filter(pk=key).delete()
            with self.assertRaises(ProgrammingError), transaction.atomic():
                AuditEvent.objects.create(
                    shop_id=FIRST,
                    membership=owner,
                    subject_id=key,
                    action="MANAGE_CREDIT",
                    reason="CREATED",
                )

    def test_invalid_creation_leaves_no_customer(self) -> None:
        key = uuid4()
        for bad in ("", " x", "x ", "x\ny", "x" * 121, "a\u202eb"):
            with self.assertRaises(ValueError):
                create_customer(OWNER, FIRST, key, bad)
        with self.assertRaises(ValueError):
            create_customer(OWNER, FIRST, UUID(int=7), "Tea")
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            self.assertFalse(Customer.objects.filter(pk=key).exists())
