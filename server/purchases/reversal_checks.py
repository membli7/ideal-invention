"""A current movement can be reversed once, even on concurrent retries."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections

from audit.models import AuditEvent
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .models import StockMovement, StockReversal
from .orders import place_order
from .receiving import receive_order
from .reversals import reverse_receipt


class ReversalTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.line = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "500",
            "cost_cents": "51",
        }
        self.first = self.deliver([self.line])

    def deliver(self, lines: list[dict[str, str]]) -> UUID:
        order = place_order(OWNER, FIRST, uuid4(), None, lines)
        return receive_order(OWNER, FIRST, uuid4(), order)

    def test_current_multiline_restores_original_values_and_retains_history(
        self,
    ) -> None:
        other = create_product(OWNER, FIRST, details())
        original = self.deliver(
            [
                {**self.line, "cost_cents": "100"},
                {**self.line, "product_id": str(other)},
            ]
        )
        key = uuid4()
        for _ in range(2):
            self.assertEqual(reverse_receipt(OWNER, FIRST, key, original), key)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            rows = StockMovement.objects.filter(shop_id=FIRST, reversal_id=key)
            self.assertEqual(rows.count(), 2)
            changed = rows.get(product_id=self.product)
            old = StockMovement.objects.get(
                shop_id=FIRST, receipt_id=original, product_id=self.product
            )
            self.assertEqual((old.after_quantity, old.after_cents), (Decimal(1), 151))
            self.assertEqual((changed.reverses_id, changed.sequence), (old.pk, 3))
            self.assertEqual(
                (
                    changed.before_quantity,
                    changed.before_cents,
                    changed.after_quantity,
                    changed.after_cents,
                ),
                (Decimal(1), 151, Decimal("0.500"), 51),
            )
            empty = rows.get(product_id=other)
            self.assertEqual((empty.after_quantity, empty.after_cents), (Decimal(0), 0))
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST, subject_id=key, reason="REVERSED"
                ).count(),
                1,
            )
        # The opening balance is identical again, but the original is no longer the head.
        for request, receipt in (
            (uuid4(), original),
            (uuid4(), self.first),
            (key, self.first),
        ):
            with self.assertRaises(RequestConflict):
                reverse_receipt(OWNER, FIRST, request, receipt)
        later = self.deliver([self.line])
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            current = StockMovement.objects.get(shop_id=FIRST, receipt_id=later)
            self.assertEqual((current.sequence, current.after_cents), (4, 102))

    def test_one_stale_line_blocks_all_and_rechecks_permissions(self) -> None:
        other = create_product(OWNER, FIRST, details())
        original = self.deliver([self.line, {**self.line, "product_id": str(other)}])
        self.deliver([self.line])
        key = uuid4()
        with self.assertRaises(RequestConflict):
            reverse_receipt(OWNER, FIRST, key, original)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(StockReversal.objects.filter(pk=key).exists())
            self.assertEqual(StockMovement.objects.filter(product_id=other).count(), 1)
        for user, shop in ((OWNER, THIRD), (OTHER, FIRST), (STAFF, FIRST)):
            with self.assertRaises(PermissionError):
                reverse_receipt(user, shop, key, original)
        with self.assertRaises(ShopNotVisible):
            reverse_receipt(OWNER, FIRST, key, uuid4())
        with self.assertRaises(ValueError):
            reverse_receipt(OWNER, FIRST, UUID(int=2), original)
        with (
            self.assertRaises(ProgrammingError),
            shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK) as actor,
        ):
            StockReversal.objects.create(
                id=key, shop_id=FIRST, actor=actor, original_id=original
            )

    def test_database_rejects_missing_and_changed_reversal_values(self) -> None:
        for empty in (True, False):
            with (
                self.assertRaises(IntegrityError),
                shop_scope(OWNER, FIRST, Action.MANAGE_PURCHASES) as actor,
            ):
                reversal = StockReversal.objects.create(
                    id=uuid4(), shop_id=FIRST, actor=actor, original_id=self.first
                )
                if not empty:
                    row = StockMovement.objects.get(
                        shop_id=FIRST, receipt_id=self.first
                    )
                    StockMovement.objects.create(
                        shop_id=FIRST,
                        product_id=self.product,
                        reversal=reversal,
                        reverses=row,
                        sequence=2,
                        unit="kg",
                        before_quantity=Decimal("0.500"),
                        before_cents=51,
                        after_quantity=Decimal(0),
                        after_cents=1,
                        shortfall=Decimal(0),
                        reconcile_cents=0,
                    )

    def test_concurrent_reversal_retries(self) -> None:
        barrier = Barrier(2, timeout=10)
        key = uuid4()

        def reverse() -> UUID:
            try:
                barrier.wait()
                return reverse_receipt(OWNER, FIRST, key, self.first)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(reverse) for _ in range(2)]
            self.assertEqual([job.result(timeout=15) for job in jobs], [key, key])
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertEqual(StockMovement.objects.filter(reversal_id=key).count(), 1)

    def test_reused_key_cannot_reverse_another_current_receipt(self) -> None:
        key = reverse_receipt(OWNER, FIRST, uuid4(), self.first)
        later = self.deliver([self.line])
        with self.assertRaises(RequestConflict):
            reverse_receipt(OWNER, FIRST, key, later)
        with self.assertRaises(PermissionError):
            reverse_receipt(STAFF, FIRST, key, self.first)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(
                StockReversal.objects.filter(shop_id=FIRST, original_id=later).exists()
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, product_id=self.product
                ).count(),
                3,
            )
        with shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK):
            self.assertFalse(StockReversal.objects.filter(pk=key).exists())
            self.assertFalse(StockMovement.objects.filter(reversal_id=key).exists())
