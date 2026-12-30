from decimal import Decimal, localcontext
from typing import Any
from unittest import TestCase

from catalog.models import MAX_CENTS, MAX_QUANTITY
from purchases.valuation import Stock
from sales.pricing import amount_sale, price_item


class PriceTests(TestCase):
    def test_credit_example_and_discount_leave_cost_unchanged(self) -> None:
        stock = Stock(Decimal(5), 65000)
        for discount in (0, 250, 40000):
            line = price_item(stock, 20000, Decimal(2), discount_cents=discount)
            self.assertEqual(line.revenue_cents, 40000 - discount)
            self.assertEqual(line.cost_cents, 26000)
            self.assertEqual(line.after, Stock(Decimal(3), 39000))
            self.assertFalse(line.negative_stock)

    def test_half_up_once_and_residual_on_depletion(self) -> None:
        with localcontext() as ctx:
            ctx.prec = 2
            first = price_item(Stock(Decimal(1), 101), 101, Decimal("0.500"))
            self.assertEqual((first.revenue_cents, first.cost_cents), (51, 51))
            last = price_item(first.after, 101, Decimal("0.5"))
            self.assertEqual(last.cost_cents, 50)
            self.assertEqual(last.after, Stock(Decimal(0), 0))
            split = price_item(Stock(Decimal(3), 100), 101, Decimal(2))
            self.assertEqual(split.cost_cents, 67)
            self.assertEqual(split.after, Stock(Decimal(1), 33))

    def test_negative_stock_and_last_known_ratio(self) -> None:
        stock = Stock(Decimal(3), 100)
        sale = price_item(stock, 200, Decimal(5))
        self.assertTrue(sale.negative_stock)
        self.assertEqual(sale.cost_cents, 167)
        self.assertEqual(sale.after, Stock(Decimal(-2), None))
        self.assertIsNone(price_item(sale.after, 200, Decimal(1)).cost_cents)
        following = price_item(sale.after, 200, Decimal(2), last_known=stock)
        self.assertEqual(following.cost_cents, 67)
        self.assertEqual(following.after, Stock(Decimal(-4), None))

    def test_missing_cost_is_never_free_or_replaced_on_positive_stock(self) -> None:
        fallback = Stock(Decimal(1), 20)
        for value in (0, None):
            sale = price_item(
                Stock(Decimal(2), value), 200, Decimal(1), last_known=fallback
            )
            self.assertEqual(sale.cost_cents, value)
            self.assertEqual(sale.after.value_cents, value)
        self.assertEqual(amount_sale(123).revenue_cents, 123)
        self.assertIsNone(amount_sale(123).cost_cents)

    def test_invalid_inputs_and_overflow(self) -> None:
        stock = Stock(Decimal(1), 10)
        bad: list[Any] = [False, True, None, "10", Decimal(10), -1, 0, 2**63]
        for value in bad:
            with self.assertRaises(ValueError):
                amount_sale(value)
            with self.assertRaises(ValueError):
                price_item(stock, value, Decimal(1))
            if type(value) is not int or value != 0:
                with self.assertRaises(ValueError):
                    price_item(stock, 100, Decimal(1), discount_cents=value)
        for quantity in ("-1", "0", "NaN", "Infinity", "0.0001", "9007199254740.992"):
            with self.assertRaises(ValueError):
                price_item(stock, 100, Decimal(quantity))
        with self.assertRaises(ValueError):
            price_item(stock, 100, Decimal("0.5"), discount_cents=51)
        with self.assertRaises(ValueError):
            price_item(stock, MAX_CENTS + 1, Decimal(1))
        with self.assertRaises(ValueError):
            price_item(stock, MAX_CENTS, MAX_QUANTITY)
        with self.assertRaises(ValueError):
            price_item(
                Stock(Decimal(-1), None),
                1,
                Decimal(1),
                last_known=Stock(Decimal(1), None),
            )
