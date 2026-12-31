"""Resolve price and stock using real movement history under forced RLS."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import OperationalError, connection, connections
from psycopg.errors import LockNotAvailable

from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from purchases.adjustments import adjust_stock
from purchases.orders import place_order
from purchases.receiving import receive_order
from purchases.reversals import reverse_receipt
from purchases.valuation import Stock
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .snapshots import locked_snapshots


class SnapshotTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())

    def deliver(self, cost: int) -> UUID:
        row = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "cost_cents": str(cost),
        }
        order = place_order(OWNER, FIRST, uuid4(), None, [row])
        return receive_order(OWNER, FIRST, uuid4(), order)

    def test_active_price_and_weighted_balance(self) -> None:
        self.deliver(100)
        self.deliver(201)
        other = create_product(OWNER, FIRST, details())
        change_product(
            OWNER,
            FIRST,
            self.product,
            {**details(), "version": "1", "sell_price_cents": "111"},
        )
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            result = locked_snapshots(actor, {self.product, other})
            self.assertEqual(result[self.product].unit_price_cents, 111)
            self.assertEqual(result[self.product].before, Stock(Decimal(2), 301))
            self.assertEqual(result[other].before, Stock(Decimal(0), 0))
            self.assertIsNone(result[other].last_known)

    def test_ignore_reversed_cost_and_retain_zero_cost(self) -> None:
        reverse_receipt(OWNER, FIRST, uuid4(), self.deliver(999))
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            self.assertIsNone(
                locked_snapshots(actor, {self.product})[self.product].last_known
            )
        self.deliver(0)
        adjust_stock(OWNER, FIRST, uuid4(), self.product, "kg", 3, "damage", Decimal(2))
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            row = locked_snapshots(actor, {self.product})[self.product]
            self.assertEqual(row.before, Stock(Decimal(-1), None))
            self.assertEqual(row.last_known, Stock(Decimal(1), 0))

    def test_positive_unpriced_balance_cannot_inherit_cost(self) -> None:
        self.deliver(300)
        adjust_stock(OWNER, FIRST, uuid4(), self.product, "kg", 1, "count", Decimal(2))
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            row = locked_snapshots(actor, {self.product})[self.product]
            self.assertEqual(row.before, Stock(Decimal(2), None))
            self.assertIsNone(row.last_known)

    def test_missing_archived_and_staff_cannot_load_cost(self) -> None:
        with (
            shop_scope(STAFF, FIRST, Action.RECORD_SALE) as actor,
            self.assertRaises(PermissionError),
        ):
            locked_snapshots(actor, {self.product})
        with (
            shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor,
            self.assertRaises(ShopNotVisible),
        ):
            locked_snapshots(actor, {self.product, uuid4()})
        change_product(
            OWNER,
            FIRST,
            self.product,
            {"request_id": str(uuid4()), "version": "1"},
            archive=True,
        )
        with (
            shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor,
            self.assertRaises(ShopNotVisible),
        ):
            locked_snapshots(actor, {self.product})

    def test_price_cannot_change_during_snapshot(self) -> None:
        def edit() -> int:
            try:
                with connection.cursor() as cursor:
                    cursor.execute("SET lock_timeout = '500ms'")
                return change_product(
                    OWNER,
                    FIRST,
                    self.product,
                    {**details(), "version": "1", "sell_price_cents": "111"},
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(1) as pool:
            with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
                locked_snapshots(actor, {self.product})
                with self.assertRaises(OperationalError) as caught:
                    pool.submit(edit).result(timeout=5)
                self.assertIsInstance(caught.exception.__cause__, LockNotAvailable)
            self.assertEqual(pool.submit(edit).result(timeout=5), 2)

    def test_same_owner_other_shop_and_transaction_boundaries(self) -> None:
        foreign = create_product(OWNER, THIRD, details())
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            with self.assertRaises(ShopNotVisible):
                locked_snapshots(actor, {foreign})
            with self.assertRaises(ValueError):
                locked_snapshots(actor, set())
        with self.assertRaises(PermissionError):
            locked_snapshots(actor, {self.product})
        with (
            shop_scope(STAFF, FIRST, Action.RECORD_SALE),
            self.assertRaises(PermissionError),
        ):
            locked_snapshots(actor, {self.product})
