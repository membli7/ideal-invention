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

from .models import Supplier
from .suppliers import create_supplier


class SupplierTests(TestCase):
    def test_retry_is_scoped_and_audited_once(self) -> None:
        key = uuid4()
        self.assertEqual(create_supplier(OWNER, FIRST, key, "Market"), key)
        self.assertEqual(create_supplier(OWNER, FIRST, key, "Market"), key)
        with self.assertRaises(RequestConflict):
            create_supplier(OWNER, FIRST, key, "Changed")
        with self.assertRaises(RequestConflict):
            create_supplier(OWNER, THIRD, key, "Market")
        with self.assertRaises(ShopNotVisible):
            create_supplier(OTHER, FIRST, key, "Market")
        with self.assertRaises(PermissionError):
            create_supplier(STAFF, FIRST, key, "Market")
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            events = AuditEvent.objects.filter(shop_id=FIRST, action="MANAGE_SUPPLIERS")
            self.assertEqual(events.filter(subject_id=key, reason="CREATED").count(), 1)
            self.assertTrue(events.filter(reason="ROLE_DENIED").exists())
        with shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK):
            self.assertEqual(Supplier.objects.get(pk=key).name, "Market")
        with shop_scope(OWNER, THIRD, Action.VIEW_SHOP):
            self.assertFalse(Supplier.objects.filter(pk=key).exists())
        self.assertFalse(Supplier.objects.exists())

    def test_concurrent_retries(self) -> None:
        key = uuid4()
        barrier = Barrier(2, timeout=10)

        def save() -> UUID:
            try:
                barrier.wait()
                return create_supplier(OWNER, FIRST, key, "Depot")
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
        key = create_supplier(OWNER, FIRST, uuid4(), "Tea")
        with shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK) as attendant:
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                Supplier.objects.create(
                    id=uuid4(), shop_id=FIRST, actor=attendant, name="X"
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
        with shop_scope(OWNER, FIRST, Action.MANAGE_SUPPLIERS) as owner:
            for shop, actor in ((THIRD, owner), (FIRST, attendant)):
                with (
                    self.assertRaises(ProgrammingError) as denied,
                    transaction.atomic(),
                ):
                    Supplier.objects.create(
                        id=uuid4(), shop_id=shop, actor=actor, name="X"
                    )
                self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Supplier.objects.filter(pk=key).update(name="Changed")
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Supplier.objects.filter(pk=key).delete()
            with self.assertRaises(ProgrammingError), transaction.atomic():
                AuditEvent.objects.create(
                    shop_id=FIRST,
                    membership=owner,
                    subject_id=key,
                    action="MANAGE_SUPPLIERS",
                    reason="CREATED",
                )

    def test_invalid_creation_leaves_no_supplier(self) -> None:
        key = uuid4()
        for bad in ("", " x", "x ", "x\ny", "x" * 121):
            with self.assertRaises(ValueError):
                create_supplier(OWNER, FIRST, key, bad)
        with self.assertRaises(ValueError):
            create_supplier(OWNER, FIRST, UUID(int=7), "Tea")
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            self.assertFalse(Supplier.objects.filter(pk=key).exists())
