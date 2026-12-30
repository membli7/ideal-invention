"""Post, reverse and correct opening balances through the restricted login."""

from concurrent.futures import ThreadPoolExecutor
from itertools import count
from threading import Barrier
from typing import Any
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

from accounts.models import User
from audit.models import AuditEvent
from shops.creation import RequestConflict, create_shop
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .accounts import ensure_account
from .models import Account, JournalRecord, Kind, LedgerEntry
from .posting import open_balance, reverse_opening

numbers = count()


class PostingTests(TestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create_user("0761" + str(next(numbers)).zfill(6))
        self.shop = create_shop(self.owner, uuid4(), "Ledger")
        self.key = uuid4()
        self.undo = uuid4()

    def test_open_reverse_correct_and_replay_old_keys(self) -> None:
        key, undo, third = self.key, self.undo, uuid4()
        for _ in range(2):
            self.assertEqual(
                open_balance(self.owner, self.shop, key, Kind.CASH, 125), key
            )
            self.assertEqual(reverse_opening(self.owner, self.shop, undo, key), undo)
            self.assertEqual(
                open_balance(
                    self.owner, self.shop, third, Kind.CASH, 100, after_reversal=undo
                ),
                third,
            )
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            for ref, expected, reason in (
                (key, (125, 0), "POSTED"),
                (undo, (0, 125), "REVERSED"),
                (third, (100, 0), "POSTED"),
            ):
                lines = LedgerEntry.objects.filter(shop_id=self.shop, journal_id=ref)
                self.assertEqual(lines.count(), 2)
                self.assertEqual(
                    list(
                        lines.filter(account__kind=Kind.CASH).values_list(
                            "debit_cents", "credit_cents"
                        )
                    ),
                    [expected],
                )
                self.assertEqual(
                    list(
                        lines.filter(account__kind=Kind.CAPITAL).values_list(
                            "debit_cents", "credit_cents"
                        )
                    ),
                    [expected[::-1]],
                )
                self.assertEqual(
                    AuditEvent.objects.filter(
                        shop_id=self.shop,
                        action="MANAGE_LEDGER",
                        subject_id=ref,
                        reason=reason,
                    ).count(),
                    1,
                )
            self.assertEqual(JournalRecord.objects.filter(shop_id=self.shop).count(), 3)
        self.assertFalse(LedgerEntry.objects.exists())

    def test_scope_and_changed_replay(self) -> None:
        open_balance(OWNER, FIRST, self.key, Kind.MPESA, 100)
        for user, shop in ((STAFF, FIRST), (OTHER, FIRST), (OTHER, THIRD)):
            with self.assertRaises(PermissionError):
                open_balance(user, shop, uuid4(), Kind.CASH, 109)
            with self.assertRaises(PermissionError):
                reverse_opening(user, shop, uuid4(), self.key)
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE):
            self.assertFalse(JournalRecord.objects.exists())
            self.assertFalse(LedgerEntry.objects.exists())
        with self.assertRaises(ShopNotVisible):
            reverse_opening(OWNER, THIRD, self.undo, self.key)
        with self.assertRaises(RequestConflict):
            open_balance(OWNER, THIRD, self.key, Kind.MPESA, 100)
        for key, kind, cents in [
            (self.key, Kind.BANK, 100),
            (self.key, Kind.MPESA, 101),
            (uuid4(), Kind.MPESA, 100),
        ]:
            with self.assertRaises(RequestConflict):
                open_balance(OWNER, FIRST, key, kind, cents)
        with self.assertRaises(RequestConflict):
            open_balance(
                OWNER, FIRST, uuid4(), Kind.MPESA, 101, after_reversal=self.key
            )
        reverse_opening(OWNER, FIRST, self.undo, self.key)
        for key, prior in (
            (uuid4(), self.key),
            (uuid4(), self.undo),
            (self.key, self.key),
        ):
            with self.assertRaises(RequestConflict):
                reverse_opening(OWNER, FIRST, key, prior)
        with self.assertRaises(RequestConflict):
            open_balance(OWNER, FIRST, uuid4(), Kind.BANK, 1, after_reversal=self.undo)
        with self.assertRaises(ShopNotVisible):
            open_balance(OWNER, FIRST, uuid4(), Kind.CASH, 10, after_reversal=uuid4())

    def test_bounds_and_invalid_inputs_leave_no_accounts(self) -> None:
        invalid: list[Any] = [0, True, 2**63, -(2**63), "1", None]
        for value in invalid:
            with self.assertRaises(ValueError):
                open_balance(self.owner, self.shop, self.key, Kind.BANK, value)
        with self.assertRaises(ValueError):
            open_balance(self.owner, self.shop, self.key, Kind.SALES, 1)
        with self.assertRaises(ValueError):
            open_balance(self.owner, self.shop, UUID(int=3), Kind.CASH, 1)
        with self.assertRaises(ValueError):
            reverse_opening(self.owner, self.shop, self.key, UUID(int=0))
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertFalse(Account.objects.filter(shop_id=self.shop).exists())
        open_balance(self.owner, self.shop, self.key, Kind.BANK, -(2**63 - 1))
        reverse_opening(self.owner, self.shop, self.undo, self.key)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertEqual(
                LedgerEntry.objects.get(
                    shop_id=self.shop, journal_id=self.key, account__kind=Kind.BANK
                ).credit_cents,
                2**63 - 1,
            )

    def test_concurrent_exact_retries_and_competing_reversals(self) -> None:
        start = Barrier(2, timeout=10)

        def post(undo: bool) -> UUID | None:
            try:
                start.wait()
                if undo:
                    return reverse_opening(self.owner, self.shop, uuid4(), self.key)
                return open_balance(self.owner, self.shop, self.key, Kind.CASH, 80)
            except RequestConflict:
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            for undo in (False, True):
                jobs = [pool.submit(post, undo) for _ in range(2)]
                self.assertEqual(
                    sum(j.result(timeout=15) is not None for j in jobs),
                    1 if undo else 2,
                )
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertEqual(LedgerEntry.objects.filter(shop_id=self.shop).count(), 4)

    def test_database_rejects_incomplete_unbalanced_and_wrong_entries(self) -> None:
        cash = ensure_account(self.owner, self.shop, Kind.CASH)
        capital = ensure_account(self.owner, self.shop, Kind.CAPITAL)
        wrong = ensure_account(self.owner, self.shop, Kind.SALES)
        foreign = ensure_account(OWNER, THIRD, Kind.CAPITAL)
        for counterpart, cents in (
            (capital, None),
            (capital, 10),
            (wrong, 11),
            (cash, 11),
            (foreign, 11),
        ):
            with (
                self.subTest(counterpart=counterpart, cents=cents),
                self.assertRaises((IntegrityError, ProgrammingError)),
                shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER) as actor,
            ):
                j = JournalRecord.objects.create(
                    id=self.key,
                    shop_id=self.shop,
                    actor=actor,
                    source_id=cash,
                    event="opening",
                    line_count=2,
                )
                LedgerEntry.objects.create(
                    shop_id=self.shop,
                    journal=j,
                    account_id=cash,
                    position=1,
                    debit_cents=11,
                )
                if cents:
                    LedgerEntry.objects.create(
                        shop_id=self.shop,
                        journal=j,
                        account_id=counterpart,
                        position=2,
                        credit_cents=cents,
                    )
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertFalse(JournalRecord.objects.filter(shop_id=self.shop).exists())
            self.assertFalse(
                AuditEvent.objects.filter(
                    shop_id=self.shop, subject_id=self.key
                ).exists()
            )

    def test_no_late_line_edits_or_forged_inverse(self) -> None:
        open_balance(self.owner, self.shop, self.key, Kind.CASH, 41)
        cash = ensure_account(self.owner, self.shop, Kind.CASH)
        capital = ensure_account(self.owner, self.shop, Kind.CAPITAL)
        with (
            self.assertRaises(IntegrityError),
            shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER) as actor,
        ):
            j = JournalRecord.objects.create(
                id=self.undo,
                shop_id=self.shop,
                actor=actor,
                source_id=cash,
                event="reversal",
                previous_id=self.key,
                line_count=2,
            )
            LedgerEntry.objects.create(
                shop_id=self.shop,
                journal=j,
                account_id=cash,
                position=1,
                credit_cents=40,
            )
            LedgerEntry.objects.create(
                shop_id=self.shop,
                journal=j,
                account_id=capital,
                position=2,
                debit_cents=40,
            )
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            with self.assertRaises(ProgrammingError), transaction.atomic():
                LedgerEntry.objects.create(
                    shop_id=self.shop,
                    journal_id=self.key,
                    position=3,
                    account_id=cash,
                    debit_cents=1,
                )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                LedgerEntry.objects.filter(shop_id=self.shop).update(debit_cents=1)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                JournalRecord.objects.filter(shop_id=self.shop).update(event="reversal")

    def test_predecessor_must_exist_before_new_journal(self) -> None:
        cash = ensure_account(self.owner, self.shop, Kind.CASH)
        with (
            shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER) as actor,
            self.assertRaises(ProgrammingError) as denied,
            transaction.atomic(),
        ):
            JournalRecord.objects.create(
                id=self.key,
                shop_id=self.shop,
                actor=actor,
                source_id=cash,
                event="opening",
                previous_id=self.undo,
                line_count=2,
            )
        self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
