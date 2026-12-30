"""Exercise both the service and forced row policies as shop_app."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import UUID

from django.db import IntegrityError, ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

from audit.models import AuditEvent
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .accounts import account_for, ensure_account
from .models import Account, Kind


class AccountTests(TestCase):
    def test_fixed_chart_is_scoped_and_audited_once(self) -> None:
        key = ensure_account(OWNER, FIRST, Kind.CASH)
        self.assertEqual(key, ensure_account(OWNER, FIRST, Kind.CASH))
        self.assertNotEqual(key, ensure_account(OWNER, THIRD, Kind.CASH))
        self.assertNotEqual(key, ensure_account(OWNER, FIRST, Kind.MPESA))
        with self.assertRaises(TypeError):
            ensure_account(OWNER, FIRST, "cash")  # raw input is not a service code
        with self.assertRaises(ShopNotVisible):
            ensure_account(OTHER, FIRST, Kind.CASH)
        for user, shop in ((STAFF, FIRST), (OTHER, THIRD)):
            with self.assertRaises(PermissionError):
                ensure_account(user, shop, Kind.CASH)
            with shop_scope(user, shop, Action.RECORD_SALE):
                self.assertFalse(Account.objects.exists())
        with shop_scope(OWNER, THIRD, Action.MANAGE_LEDGER):
            self.assertFalse(Account.objects.filter(pk=key).exists())
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            events = AuditEvent.objects.filter(shop_id=FIRST, action="MANAGE_LEDGER")
            self.assertEqual(events.filter(subject_id=key, reason="CREATED").count(), 1)
            self.assertTrue(events.filter(reason="ROLE_DENIED").exists())
        self.assertFalse(Account.objects.exists())

    def test_concurrent_initialization(self) -> None:
        start = Barrier(2, timeout=10)

        def save() -> UUID:
            try:
                start.wait()
                return ensure_account(OWNER, FIRST, Kind.BANK)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(save) for _ in range(2)]
            a, b = [t.result(timeout=15) for t in tasks]
        self.assertEqual(a, b)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(
                AuditEvent.objects.filter(shop_id=FIRST, subject_id=a).count(), 1
            )

    def test_direct_writes_and_forged_audit_denied(self) -> None:
        key = ensure_account(OWNER, FIRST, Kind.INVENTORY)
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as staff:
            with self.assertRaises(PermissionError):
                account_for(staff, Kind.CAPITAL)
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                Account.objects.create(shop_id=FIRST, actor=staff, kind=Kind.CAPITAL)
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER) as owner:
            for shop, actor in ((THIRD, owner), (FIRST, staff)):
                with (
                    self.assertRaises(ProgrammingError) as denied,
                    transaction.atomic(),
                ):
                    Account.objects.create(shop_id=shop, actor=actor, kind=Kind.CAPITAL)
                self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            for kind in ("unsupported", Kind.INVENTORY):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    Account.objects.create(shop_id=FIRST, actor=owner, kind=kind)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Account.objects.filter(pk=key).update(kind=Kind.CAPITAL)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Account.objects.filter(pk=key).delete()
            with self.assertRaises(ProgrammingError), transaction.atomic():
                AuditEvent.objects.create(
                    shop_id=FIRST,
                    membership=owner,
                    subject_id=key,
                    action="MANAGE_LEDGER",
                    reason="CREATED",
                )
