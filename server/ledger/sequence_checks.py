"""Compare every committed prefix and replay with a simple account model."""

from collections import Counter
from itertools import product
from unittest import TestCase
from uuid import UUID, uuid4

from accounts.models import User
from audit.models import AuditEvent
from shops.creation import create_shop
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Kind, LedgerEntry
from .posting import open_balance, reverse_opening

_KINDS = (Kind.CASH, Kind.BANK, Kind.MPESA, Kind.AGENT_FLOAT)
_AMOUNTS = (1, -1, 2**63 - 1, 1 - 2**63, 1234567890123456, -59)


class SequenceTests(TestCase):
    def test_every_persisted_prefix_balances_and_replays_once(self) -> None:
        owner = User.objects.create_user("0797700023")
        for shift in range(len(_KINDS)):
            shop = create_shop(owner, uuid4(), "Opening test")
            active: dict[Kind, int] = {}
            latest: dict[Kind, UUID] = {}
            history: list[tuple[UUID, Kind, int | None, UUID | None]] = []
            # Interleave all four accounts, varying polarity and magnitude.
            for i, (k, a) in enumerate(product(range(8), range(len(_AMOUNTS)))):
                kind = _KINDS[(a + k + shift) % len(_KINDS)]
                key = uuid4()
                if kind in active:
                    del active[kind]
                    history.append((key, kind, None, latest[kind]))
                else:
                    active[kind] = _AMOUNTS[(a + k * 2 + shift) % len(_AMOUNTS)]
                    history.append((key, kind, active[kind], latest.get(kind)))
                latest[kind] = key

                # Replay an operation, including old keys after corrections.
                replay = history[(i * 7 + shift) % len(history)]
                for entry, account, cents, previous in (history[-1], replay):
                    if cents is None:
                        if previous is None:
                            self.fail("Reversal without an opening")
                        result = reverse_opening(owner, shop, entry, previous)
                    else:
                        result = open_balance(
                            owner, shop, entry, account, cents, after_reversal=previous
                        )
                    self.assertEqual(result, entry)
                with (
                    self.subTest(shift=shift, step=i),
                    shop_scope(owner, shop, Action.MANAGE_LEDGER),
                ):
                    self._check_prefix(shop, active, {item[0] for item in history})

    def _check_prefix(
        self, shop: UUID, active: dict[Kind, int], expected: set[UUID]
    ) -> None:
        totals: Counter[UUID] = Counter()
        balances: Counter[str] = Counter()
        rows = LedgerEntry.objects.filter(shop_id=shop).select_related("account")
        self.assertEqual(len(rows), 2 * len(expected))
        for row in rows:
            net = row.debit_cents - row.credit_cents
            totals[row.journal_id] += net
            balances[row.account.kind] += net
        self.assertEqual(set(totals), expected)
        self.assertFalse(any(totals.values()))
        for kind in _KINDS:
            self.assertEqual(balances[kind], active.get(kind, 0))
        self.assertEqual(balances[Kind.CAPITAL], -sum(active.values()))
        events = AuditEvent.objects.filter(
            shop_id=shop, action="MANAGE_LEDGER", reason__in=["POSTED", "REVERSED"]
        )
        self.assertCountEqual([event.subject_id for event in events], expected)
