"""Adjustment authorization, stale snapshots and append-only audit."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction
from django.utils.timezone import now

from audit.models import AuditEvent
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .adjustments import adjust_stock
from .assignments import assign_delivery
from .confirmations import confirm_delivery
from .models import StockMovement
from .orders import place_order
from .receiving import receive_order
from .reversals import reverse_receipt


class AdjustmentTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.key = uuid4()
        self.line = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "cost_cents": "101",
        }
        self.deliver()

    def deliver(self) -> None:
        order = place_order(OWNER, FIRST, uuid4(), None, [self.line])
        receive_order(OWNER, FIRST, uuid4(), order)

    def test_loss_and_count_replay_preserve_history(self) -> None:
        for _ in range(2):
            self.assertEqual(
                adjust_stock(
                    OWNER,
                    FIRST,
                    self.key,
                    self.product,
                    "kg",
                    1,
                    "damage",
                    Decimal("0.500"),
                ),
                self.key,
            )
        for unit, seq, reason, qty in (
            ("g", 1, "damage", "0.5"),
            ("kg", 1, "theft", "0.5"),
            ("kg", 1, "damage", "0.2"),
            ("kg", 2, "damage", "0.5"),
        ):
            with self.assertRaises(RequestConflict):
                adjust_stock(
                    OWNER,
                    FIRST,
                    self.key,
                    self.product,
                    unit,
                    seq,
                    reason,
                    Decimal(qty),
                )
        with self.assertRaises(RequestConflict):
            adjust_stock(
                OWNER, FIRST, uuid4(), self.product, "kg", 1, "count", Decimal(2)
            )
        adjust_stock(OWNER, FIRST, uuid4(), self.product, "kg", 2, "count", Decimal(2))
        self.deliver()
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            rows = StockMovement.objects.filter(
                shop_id=FIRST, product_id=self.product
            ).order_by("sequence")
            self.assertEqual(
                [(r.after_quantity, r.after_cents) for r in rows],
                [
                    (Decimal(1), 101),
                    (Decimal("0.500"), 50),
                    (Decimal(2), None),
                    (Decimal(3), None),
                ],
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST,
                    subject_id=self.key,
                    action="ADJUST_STOCK",
                    reason="DAMAGE",
                ).count(),
                1,
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                rows.filter(pk=self.key).update(after_cents=99)

    def test_role_scope_unit_and_invalid_inputs(self) -> None:
        for actor, shop in ((OTHER, FIRST), (STAFF, FIRST), (OWNER, THIRD)):
            with self.assertRaises(PermissionError):
                adjust_stock(
                    actor, shop, self.key, self.product, "kg", 1, "expiry", Decimal(1)
                )
        with self.assertRaises(RequestConflict):
            adjust_stock(
                OWNER, FIRST, self.key, self.product, "g", 1, "expiry", Decimal(1)
            )
        with self.assertRaises(ShopNotVisible):
            adjust_stock(OWNER, FIRST, self.key, uuid4(), "kg", 1, "expiry", Decimal(1))
        for key, seq, qty, reason in (
            (UUID(int=1), 1, "1", "damage"),
            (self.key, True, "2", "damage"),
            (self.key, 1, "1", "sale"),
            (self.key, 1, "-1", "count"),
        ):
            with self.assertRaises(ValueError):
                adjust_stock(
                    OWNER, FIRST, key, self.product, "kg", seq, reason, Decimal(qty)
                )

    def test_cannot_forge_opening_or_cost(self) -> None:
        with shop_scope(OWNER, FIRST, Action.ADJUST_STOCK) as member:
            for opening, closing in ((101, 99), (102, 51)):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    StockMovement.objects.create(
                        id=uuid4(),
                        shop_id=FIRST,
                        product_id=self.product,
                        unit="kg",
                        sequence=2,
                        before_quantity=Decimal(1),
                        after_quantity=Decimal("0.500"),
                        before_cents=opening,
                        after_cents=closing,
                        shortfall=Decimal(0),
                        reconcile_cents=0,
                        adjusted_by=member,
                        reason="damage",
                        adjusted_at=now(),
                    )

    def test_two_counts_based_on_same_sequence_only_one_wins(self) -> None:
        barrier = Barrier(2, timeout=10)

        def post(value: int) -> bool:
            try:
                barrier.wait()
                adjust_stock(
                    OWNER,
                    FIRST,
                    uuid4(),
                    self.product,
                    "kg",
                    1,
                    "count",
                    Decimal(value),
                )
                return True
            except RequestConflict:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(post, v) for v in (0, 2)]
            self.assertEqual(sum(job.result(timeout=15) for job in jobs), 1)

    def test_shortfall_matches_owner_and_attendant_and_reverses_exactly(self) -> None:
        with shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK) as member:
            recipient = member.pk
        adjust_stock(
            OWNER, FIRST, self.key, self.product, "kg", 1, "theft", Decimal("1.5")
        )
        for attendant in (True, False):
            order = place_order(OWNER, FIRST, uuid4(), None, [self.line])
            if attendant:
                assignment = assign_delivery(OWNER, FIRST, uuid4(), order, recipient)
                receipt = confirm_delivery(
                    STAFF, FIRST, uuid4(), assignment, {str(self.product): "1000"}
                )
            else:
                receipt = receive_order(OWNER, FIRST, uuid4(), order)
            with shop_scope(OWNER, FIRST, Action.VIEW_COST):
                row = StockMovement.objects.get(shop_id=FIRST, receipt_id=receipt)
                self.assertEqual(
                    (
                        row.shortfall,
                        row.reconcile_cents,
                        row.after_quantity,
                        row.after_cents,
                    ),
                    (Decimal("0.5"), 50, Decimal("0.5"), 51),
                )
            reversal = reverse_receipt(OWNER, FIRST, uuid4(), receipt)
            with shop_scope(OWNER, FIRST, Action.VIEW_COST):
                row = StockMovement.objects.get(shop_id=FIRST, reversal_id=reversal)
                self.assertEqual(
                    (row.after_quantity, row.after_cents), (Decimal("-0.5"), None)
                )

    def test_first_count_and_cross_shop_collision(self) -> None:
        other = create_product(OWNER, THIRD, details())
        adjust_stock(OWNER, THIRD, self.key, other, "kg", 0, "count", Decimal("1.250"))
        with self.assertRaises(RequestConflict):
            adjust_stock(
                OWNER, FIRST, self.key, self.product, "kg", 1, "theft", Decimal(1)
            )
        with shop_scope(OWNER, THIRD, Action.VIEW_COST):
            row = StockMovement.objects.get(shop_id=THIRD, pk=self.key)
            self.assertEqual(
                (row.before_cents, row.after_cents, row.sequence), (0, None, 1)
            )
