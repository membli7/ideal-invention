"""Exercise the resalable path as shop_app, including ledger and stock."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import connections

from catalog.creation import create_product
from catalog.creation_checks import details
from ledger.models import LedgerEntry
from purchases.models import StockMovement
from purchases.orders import place_order
from purchases.receiving import receive_order
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF
from shops.scope import shop_scope

from .models import ItemReturn, SaleLine
from .posting import record_items
from .refunds import record_discarded_return, record_resalable_return


class StockReturnTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.row = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
        }

    def sell(self, units: int, cash: int, *, priced: bool = True) -> UUID:
        if priced:
            order = place_order(
                OWNER, FIRST, uuid4(), None, [{**self.row, "cost_cents": "101"}]
            )
            receive_order(OWNER, FIRST, uuid4(), order)
        sale = record_items(
            OWNER,
            FIRST,
            uuid4(),
            [
                {
                    **self.row,
                    "quantity_thousandths": str(units * 1000),
                    "discount_cents": str(2550 * units - cash),
                }
            ],
            cash=cash,
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            return SaleLine.objects.get(shop_id=FIRST, sale_id=sale).id

    def test_same_request_concurrently_posts_once_and_cannot_change_disposition(
        self,
    ) -> None:
        line = self.sell(1, 2550)
        key = uuid4()
        with self.assertRaises(PermissionError):
            record_resalable_return(STAFF, FIRST, key, line, Decimal("0.5"), cash=1275)
        gate = Barrier(2)

        def submit() -> UUID:
            try:
                gate.wait(timeout=10)
                return record_resalable_return(
                    OWNER, FIRST, key, line, Decimal("0.5"), cash=1275
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            calls = [pool.submit(submit) for _ in range(2)]
            self.assertEqual([c.result() for c in calls], [key, key])
        with self.assertRaises(RequestConflict):
            record_discarded_return(OWNER, FIRST, key, line, Decimal("0.5"), cash=1275)
        record_discarded_return(OWNER, FIRST, uuid4(), line, Decimal("0.5"), cash=1275)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            moves = StockMovement.objects.filter(shop_id=FIRST, product_id=self.product)
            self.assertEqual(moves.count(), 3)
            move = moves.get(item_return_id=key)
            self.assertEqual(
                (move.after_quantity, move.after_cents), (Decimal("0.5"), 51)
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", "debit_cents", "credit_cents"
                ),
                [
                    ("sales_returns", 1275, 0),
                    ("cash", 0, 1275),
                    ("inventory", 51, 0),
                    ("cogs", 0, 51),
                ],
            )

    def test_return_covers_negative_quantity_before_putting_value_on_shelf(
        self,
    ) -> None:
        line = self.sell(2, 5100)
        key = uuid4()
        record_resalable_return(OWNER, FIRST, key, line, Decimal("1.5"), cash=3825)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            move = StockMovement.objects.get(shop_id=FIRST, item_return_id=key)
            self.assertEqual(
                (move.before_quantity, move.after_quantity, move.after_cents),
                (-1, Decimal("0.5"), 51),
            )
            self.assertEqual((move.shortfall, move.reconcile_cents), (1, 101))
            self.assertEqual(
                ItemReturn.objects.get(shop_id=FIRST, pk=key).cost_cents, 152
            )
            self.assertEqual(
                LedgerEntry.objects.get(
                    shop_id=FIRST, journal_id=key, account__kind="cogs"
                ).credit_cents,
                152,
            )

    def test_no_invented_cost_for_negative_unknown_stock(self) -> None:
        line = self.sell(1, 2550, priced=False)
        key = uuid4()
        record_resalable_return(OWNER, FIRST, key, line, Decimal("0.5"), cash=1275)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            move = StockMovement.objects.get(shop_id=FIRST, item_return_id=key)
            self.assertEqual(move.after_quantity, Decimal("-0.5"))
            self.assertIsNone(move.after_cents)
            self.assertIsNone(move.reconcile_cents)
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", flat=True
                ),
                ["sales_returns", "cash"],
            )

    def test_zero_refund_can_restore_positive_cost(self) -> None:
        line = self.sell(1, 1)
        key = uuid4()
        record_resalable_return(OWNER, FIRST, key, line, Decimal("0.1"))
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertEqual(
                StockMovement.objects.get(
                    shop_id=FIRST, item_return_id=key
                ).after_cents,
                10,
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", "debit_cents", "credit_cents"
                ),
                [("inventory", 10, 0), ("cogs", 0, 10)],
            )

    def test_mixed_disposition_and_split_tender_use_original_residual(self) -> None:
        order = place_order(
            OWNER, FIRST, uuid4(), None, [{**self.row, "cost_cents": "101"}]
        )
        receive_order(OWNER, FIRST, uuid4(), order)
        sale = record_items(
            STAFF,
            FIRST,
            uuid4(),
            [{**self.row, "discount_cents": "0"}],
            cash=2000,
            mpesa=550,
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            line = SaleLine.objects.get(shop_id=FIRST, sale_id=sale).id
        record_discarded_return(OWNER, FIRST, uuid4(), line, Decimal("0.5"), cash=1275)
        key = uuid4()
        record_resalable_return(
            OWNER, FIRST, key, line, Decimal("0.5"), cash=725, mpesa=550
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            row = ItemReturn.objects.get(shop_id=FIRST, pk=key)
            self.assertEqual(row.returned_before, Decimal("0.5"))
            self.assertEqual(
                StockMovement.objects.get(
                    shop_id=FIRST, item_return_id=key
                ).after_cents,
                50,
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", "debit_cents", "credit_cents"
                ),
                [
                    ("sales_returns", 1275, 0),
                    ("cash", 0, 725),
                    ("mpesa", 0, 550),
                    ("inventory", 50, 0),
                    ("cogs", 0, 50),
                ],
            )

    def test_journal_conflict_rolls_back_the_stock_movement(self) -> None:
        line = self.sell(1, 2550)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            key = SaleLine.objects.get(shop_id=FIRST, pk=line).sale_id
        with self.assertRaises(RequestConflict):
            record_resalable_return(OWNER, FIRST, key, line, Decimal(1), cash=2550)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(
                ItemReturn.objects.filter(shop_id=FIRST, line_id=line).exists()
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, product_id=self.product
                ).count(),
                2,
            )
