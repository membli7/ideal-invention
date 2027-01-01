"""Amount sale credit under the restricted shop_app role."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import ProgrammingError, connections, transaction
from django.utils import timezone
from psycopg.errors import InsufficientPrivilege

from audit.models import AuditEvent
from customers.credit import create_customer
from customers.models import DebtEntry
from ledger.models import JournalRecord, LedgerEntry
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .amounts import record_amount
from .models import AmountSaleRecord
from .receipts import receipt


class CreditTests(TestCase):
    def test_receivable_is_not_cash_and_replay_cannot_create_more_debt(self) -> None:
        customer = create_customer(OWNER, FIRST, uuid4(), "Private")
        second = create_customer(OWNER, FIRST, uuid4(), "Private")
        for cash, mobile, unpaid in ((0, 0, 100), (5, 0, 95), (0, 13, 87), (1, 2, 97)):
            key = uuid4()
            for _ in range(2):
                self.assertEqual(
                    record_amount(
                        OWNER,
                        FIRST,
                        key,
                        100,
                        cash=cash,
                        mpesa=mobile,
                        credit=unpaid,
                        customer_id=customer,
                    ),
                    key,
                )
            with self.assertRaises(RequestConflict):
                record_amount(
                    OWNER,
                    FIRST,
                    key,
                    100,
                    cash=cash,
                    mpesa=mobile,
                    credit=unpaid,
                    customer_id=second,
                )
            with self.assertRaises(RequestConflict):
                record_amount(OWNER, FIRST, key, 100, cash=100)
            data = receipt(OWNER, FIRST, key)
            self.assertEqual(
                (data["total_cents"], data["credit_cents"]), ("100", str(unpaid))
            )
            self.assertNotIn(str(customer), str(data))
            self.assertNotIn("Private", str(data))
            with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
                row = AmountSaleRecord.objects.get(shop_id=FIRST, pk=key)
                self.assertIsNone(row.cost_cents)
                debt = DebtEntry.objects.get(shop_id=FIRST, pk=key)
                self.assertEqual(
                    (debt.customer_id, debt.cents, debt.occurred_at),
                    (customer, unpaid, row.created_at),
                )
                expected = [
                    (kind, value, 0)
                    for kind, value in (
                        ("cash", cash),
                        ("mpesa", mobile),
                        ("receivable", unpaid),
                    )
                    if value
                ]
                expected.append(("sales", 0, 100))
                entries = LedgerEntry.objects.filter(
                    shop_id=FIRST, journal_id=key
                ).order_by("position")
                self.assertEqual(
                    list(
                        entries.values_list(
                            "account__kind", "debit_cents", "credit_cents"
                        )
                    ),
                    expected,
                )
                self.assertEqual(
                    list(entries.values_list("position", flat=True)),
                    list(range(1, len(expected) + 1)),
                )
            for user, shop in ((STAFF, FIRST), (OWNER, THIRD)):
                with shop_scope(user, shop, Action.RECORD_SALE):
                    self.assertFalse(DebtEntry.objects.filter(pk=key).exists())
                with self.assertRaises(ShopNotVisible):
                    receipt(user, shop, key)

    def test_concurrent_credit_retries_share_one_debt_and_one_audit_event(self) -> None:
        key = uuid4()
        customer = create_customer(OWNER, FIRST, uuid4(), "Private")
        barrier = Barrier(2, timeout=10)

        def post() -> UUID:
            try:
                barrier.wait()
                return record_amount(
                    OWNER,
                    FIRST,
                    key,
                    2**63 - 1,
                    cash=1,
                    mpesa=1,
                    credit=2**63 - 3,
                    customer_id=customer,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(post) for _ in range(2)]
            self.assertEqual([task.result(timeout=15) for task in tasks], [key, key])
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertEqual(
                DebtEntry.objects.get(shop_id=FIRST, pk=key).cents, 2**63 - 3
            )
            self.assertEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).count(), 4
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST, subject_id=key, action="RECORD_SALE"
                ).count(),
                1,
            )

    def test_invalid_or_unavailable_credit_never_posts(self) -> None:
        key = uuid4()
        local = create_customer(OWNER, FIRST, uuid4(), "Local")
        away = create_customer(OWNER, THIRD, uuid4(), "Other")
        with self.assertRaises(ShopNotVisible):
            record_amount(OWNER, FIRST, key, 10, credit=10, customer_id=away)
        with self.assertRaises(PermissionError):
            record_amount(STAFF, FIRST, key, 10, credit=10, customer_id=local)
        for customer, credit in ((local, 9), (None, 10), (local, 11), (local, 0)):
            with self.assertRaises(ValueError):
                record_amount(
                    OWNER, FIRST, key, 10, credit=credit, customer_id=customer
                )
        for actor, customer in ((STAFF, local), (OWNER, away)):
            with shop_scope(actor, FIRST, Action.RECORD_SALE) as member:
                with (
                    self.assertRaises(ProgrammingError) as denied,
                    transaction.atomic(),
                ):
                    AmountSaleRecord.objects.create(
                        id=key,
                        shop_id=FIRST,
                        actor=member,
                        unitemised_cents=10,
                        cash_cents=0,
                        mpesa_cents=0,
                        credit_cents=10,
                        customer_id=customer,
                    )
                self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertFalse(AmountSaleRecord.objects.filter(pk=key).exists())
            self.assertFalse(JournalRecord.objects.filter(pk=key).exists())
            self.assertFalse(DebtEntry.objects.filter(pk=key).exists())
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DebtEntry.objects.create(
                    id=key,
                    shop_id=FIRST,
                    customer_id=local,
                    cents=99,
                    occurred_at=timezone.now(),
                )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DebtEntry.objects.filter(pk=key).update(cents=99)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DebtEntry.objects.filter(pk=key).delete()
