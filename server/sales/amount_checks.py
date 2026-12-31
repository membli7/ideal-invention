"""Record unitemised sales with the restricted database login."""

from concurrent.futures import ThreadPoolExecutor
from itertools import count
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

from accounts.models import User
from audit.models import AuditEvent
from ledger.accounts import ensure_account
from ledger.models import Account, JournalRecord, Kind, LedgerEntry
from ledger.posting import open_balance, reverse_opening
from shops.changes import change_staff
from shops.creation import RequestConflict, create_shop
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .amounts import record_amount
from .models import AmountSaleRecord

numbers = count()


class AmountTests(TestCase):
    def setUp(self) -> None:
        self.owner, self.staff, self.other = [
            User.objects.create_user("0762" + str(next(numbers)).zfill(6))
            for _ in range(3)
        ]
        self.shop = create_shop(self.owner, uuid4(), "Shop")
        self.member = change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.key = uuid4()

    def check_post(self, key: UUID, cash: int, mpesa: int) -> None:
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            sale = AmountSaleRecord.objects.get(shop_id=self.shop, pk=key)
            self.assertEqual(sale.unitemised_cents, cash + mpesa)
            self.assertIsNone(sale.cost_cents)
            journal = JournalRecord.objects.get(shop_id=self.shop, pk=key)
            self.assertEqual(journal.actor_id, sale.actor_id)
            self.assertEqual((journal.event, journal.source_id), ("sale", key))
            expected = []
            if cash:
                expected.append(("cash", cash, 0))
            if mpesa:
                expected.append(("mpesa", mpesa, 0))
            expected.append(("sales", 0, cash + mpesa))
            self.assertEqual(journal.line_count, len(expected))
            entries = LedgerEntry.objects.filter(
                shop_id=self.shop, journal_id=key
            ).order_by("position")
            self.assertEqual(
                list(
                    entries.values_list("account__kind", "debit_cents", "credit_cents")
                ),
                expected,
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=self.shop,
                    subject_id=key,
                    membership_id=sale.actor_id,
                    action="RECORD_SALE",
                    reason="POSTED",
                ).count(),
                1,
            )

    def test_replay_cash_mpesa_split_and_unknown_cost(self) -> None:
        for user in (self.staff, self.owner):
            for cash, mpesa in ((1, 0), (0, 505), (2**63 - 2, 1)):
                key = uuid4()
                for _ in range(2):
                    self.assertEqual(
                        record_amount(
                            user, self.shop, key, cash + mpesa, cash=cash, mpesa=mpesa
                        ),
                        key,
                    )
                self.check_post(key, cash, mpesa)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertEqual(Account.objects.filter(shop_id=self.shop).count(), 3)

    def test_attendant_visibility_and_revocation(self) -> None:
        record_amount(self.staff, self.shop, self.key, 30, cash=30)
        record_amount(self.owner, self.shop, uuid4(), 50, mpesa=50)
        with shop_scope(self.staff, self.shop, Action.RECORD_SALE):
            self.assertEqual(
                list(
                    AmountSaleRecord.objects.filter(shop_id=self.shop).values_list(
                        "id", flat=True
                    )
                ),
                [self.key],
            )
            self.assertFalse(Account.objects.filter(shop_id=self.shop).exists())
            self.assertFalse(JournalRecord.objects.filter(shop_id=self.shop).exists())
            self.assertFalse(LedgerEntry.objects.filter(shop_id=self.shop).exists())
        with self.assertRaises(ShopNotVisible):
            record_amount(self.other, self.shop, self.key, 30, cash=30)
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        with self.assertRaises(ShopNotVisible):
            record_amount(self.staff, self.shop, self.key, 30, cash=30)

    def test_changed_payload_actor_and_cross_shop_conflicts(self) -> None:
        other = create_shop(self.other, uuid4(), "Other")
        record_amount(self.staff, self.shop, self.key, 10, cash=10)
        for user, shop, cash, mpesa in (
            (self.staff, self.shop, 9, 1),
            (self.staff, self.shop, 11, 0),
            (self.owner, self.shop, 10, 0),
            (self.other, other, 10, 0),
        ):
            with self.assertRaises(RequestConflict):
                record_amount(
                    user, shop, self.key, cash + mpesa, cash=cash, mpesa=mpesa
                )
        with shop_scope(self.other, other, Action.RECORD_SALE):
            self.assertFalse(AmountSaleRecord.objects.filter(pk=self.key).exists())
            self.assertFalse(Account.objects.filter(shop_id=other).exists())
        self.check_post(self.key, 10, 0)

    def test_bad_tender_or_id_has_no_effect(self) -> None:
        for key, total, cash in (
            (UUID(int=0), 1, 1),
            (self.key, 10, 9),
            (self.key, 1, True),
            (self.key, 0, 0),
        ):
            with self.assertRaises(ValueError):
                record_amount(self.owner, self.shop, key, total, cash=cash)
        with shop_scope(self.owner, self.shop, Action.RECORD_SALE):
            self.assertFalse(
                AmountSaleRecord.objects.filter(shop_id=self.shop).exists()
            )
            self.assertFalse(Account.objects.filter(shop_id=self.shop).exists())

    def test_no_direct_journal_or_forged_actor_or_mutation(self) -> None:
        cash = ensure_account(self.owner, self.shop, Kind.CASH)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER) as owner:
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                JournalRecord.objects.create(
                    id=cash,
                    event="sale",
                    actor=owner,
                    shop_id=self.shop,
                    source_id=cash,
                    line_count=2,
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                AmountSaleRecord.objects.create(
                    id=self.key,
                    actor_id=self.member,
                    shop_id=self.shop,
                    unitemised_cents=1,
                    cash_cents=1,
                    mpesa_cents=0,
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            with self.assertRaises(IntegrityError), transaction.atomic():
                AmountSaleRecord.objects.create(
                    id=self.key,
                    actor=owner,
                    shop_id=self.shop,
                    unitemised_cents=2,
                    cash_cents=1,
                    mpesa_cents=0,
                )
        record_amount(self.owner, self.shop, cash, 20, cash=20)
        with shop_scope(self.owner, self.shop, Action.RECORD_SALE) as owner:
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                JournalRecord.objects.create(
                    id=uuid4(),
                    event="opening",
                    actor=owner,
                    shop_id=self.shop,
                    source_id=cash,
                    previous_id=cash,
                    line_count=2,
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            rows = AmountSaleRecord.objects.filter(shop_id=self.shop, pk=cash)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                rows.update(cash_cents=10, unitemised_cents=10)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                rows.delete()
        open_balance(self.owner, self.shop, self.key, Kind.CASH, 15)
        with self.assertRaises(RequestConflict):
            reverse_opening(self.owner, self.shop, uuid4(), cash)
        self.check_post(cash, 20, 0)

    def test_existing_journal_key_rolls_back_sale_and_accounts(self) -> None:
        open_balance(self.owner, self.shop, self.key, Kind.BANK, 10)
        with self.assertRaises(RequestConflict):
            record_amount(self.staff, self.shop, self.key, 15, mpesa=15)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertFalse(
                AmountSaleRecord.objects.filter(shop_id=self.shop).exists()
            )
            self.assertEqual(Account.objects.filter(shop_id=self.shop).count(), 2)

    def test_concurrent_same_key(self) -> None:
        start = Barrier(2)

        def attempt() -> UUID:
            try:
                start.wait(timeout=5)
                return record_amount(
                    self.staff, self.shop, self.key, 30, cash=10, mpesa=20
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(attempt) for _ in range(2)]
            self.assertEqual(
                [future.result(timeout=10) for future in futures], [self.key] * 2
            )
        self.check_post(self.key, 10, 20)
