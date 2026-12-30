from collections import Counter
from dataclasses import FrozenInstanceError
from itertools import product
from typing import Any
from unittest import TestCase
from uuid import UUID

from ledger.journal import Entry, Journal

CASH, BANK, CAPITAL = (UUID(int=i) for i in (1, 2, 3))
MAX = 2**63 - 1


class JournalTests(TestCase):
    def test_exact_split_and_inverse(self) -> None:
        entries = (Entry(CASH, 101), Entry(BANK, MAX - 101), Entry(CAPITAL, 0, MAX))
        journal = Journal(entries)
        self.assertEqual(
            journal.inverse().entries,
            (Entry(CASH, 0, 101), Entry(BANK, 0, MAX - 101), Entry(CAPITAL, MAX)),
        )
        self.assertEqual(journal.inverse().inverse(), journal)
        for target, field, change in (
            (entries[0], "debit_cents", 1),
            (journal, "entries", ()),
        ):
            with self.subTest(field=field), self.assertRaises(FrozenInstanceError):
                setattr(target, field, change)

    def test_invalid_entries(self) -> None:
        invalid: list[tuple[Any, Any, Any]] = [
            (None, 1, 0),
            (str(BANK), 1, 0),
            (CASH, True, 0),
            (CASH, 0, False),
            (CASH, "1", 0),
            (BANK, None, 1),
            (BANK, 0, 0),
            (BANK, 1, 1),
            (CASH, -1, 0),
            (BANK, 0, -1),
            (CASH, MAX + 1, 0),
            (BANK, 0, MAX + 1),
        ]
        for row in invalid:
            with self.subTest(row=row), self.assertRaises(ValueError):
                Entry(*row)

    def test_invalid_journals(self) -> None:
        debit, credit = Entry(CASH, 1), Entry(BANK, 0, 1)
        invalid: list[Any] = [
            (),
            (debit,),
            (debit, credit, debit),
            (debit, Entry(BANK, 0, 2)),
            (debit, Entry(CASH, 0, 1)),
            (debit, None),
            [debit, credit],
        ]
        for rows in invalid:
            with self.subTest(rows=rows), self.assertRaises(ValueError):
                Journal(rows)

    def test_every_prefix_balances_and_unwinds(self) -> None:
        # Exhaust all five-event sequences over split funding, transfers and their inverses.
        funding = Journal((Entry(CASH, 501), Entry(BANK, 499), Entry(CAPITAL, 0, 1000)))
        transfer = Journal((Entry(BANK, 101), Entry(CASH, 0, 101)))
        events = (funding, transfer, funding.inverse(), transfer.inverse())
        for sequence in product(events, repeat=5):
            balances: Counter[UUID] = Counter()
            for event in (*sequence, *(item.inverse() for item in reversed(sequence))):
                for line in event.entries:
                    balances[line.account_id] += line.debit_cents - line.credit_cents
                self.assertEqual(sum(balances.values()), 0)
            self.assertFalse(any(balances.values()))
