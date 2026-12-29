from decimal import Decimal as D
from decimal import localcontext
from unittest import TestCase

from purchases.valuation import Stock, receive


class ValuationTests(TestCase):
    def test_receipts_weight_by_quantity_and_reverse_in_order(self) -> None:
        empty = Stock(D(0), 0)
        first = receive(empty, D(2), 20000)
        second = receive(first.after, D(3), 45000)
        self.assertEqual(second.after, Stock(D(5), 65000))
        self.assertEqual(second.after.cost_for(D(1)), 13000)
        self.assertEqual(second.after.cost_for(D(2)), 26000)
        self.assertEqual(second.after.cost_for(D(5)), 65000)
        self.assertEqual(second.reverse(second.after), first.after)
        self.assertEqual(first.reverse(first.after), empty)
        with self.assertRaises(ValueError):
            first.reverse(second.after)

    def test_round_only_the_extended_line_and_keep_exact_thousandths(self) -> None:
        self.assertEqual(Stock(D(1), 101).cost_for(D("0.500")), 51)
        lot = Stock(D(3), 100)
        self.assertEqual(lot.cost_for(D(2)), 67)
        self.assertEqual(lot.cost_for(D(3)), 100)
        with localcontext() as context:
            context.prec = 4
            received = receive(Stock(D("1000.001"), 1000), D("0.002"), 1)
            self.assertEqual(received.after, Stock(D("1000.003"), 1001))
            self.assertEqual(received.after.cost_for(D("1000.003")), 1001)

    def test_unknown_is_distinct_from_zero_and_survives_receipt(self) -> None:
        unknown = Stock(D("1.5"), None)
        self.assertIsNone(unknown.cost_for(D(1)))
        self.assertEqual(Stock(D("1.5"), 0).cost_for(D(1)), 0)
        result = receive(unknown, D("1.500"), 6000)
        self.assertEqual(result.after, Stock(D(3), None))
        self.assertEqual(result.reverse(result.after), unknown)

    def test_replenishment_separates_prior_shortfall(self) -> None:
        cases: tuple[tuple[str, str, int | None, int], ...] = (
            ("-0.5", "0.500", 51, 50),
            ("-1", "0", 0, 101),
            ("-2", "-1", None, 101),
        )
        for start, end, remaining, reconcile in cases:
            with self.subTest(start=start):
                before = Stock(D(start), None)
                result = receive(before, D(1), 101)
                self.assertEqual(result.after, Stock(D(end), remaining))
                self.assertEqual(result.reconcile_cents, reconcile)
                self.assertEqual(result.shortfall, min(-D(start), D(1)))
                self.assertEqual(result.reverse(result.after), before)

    def test_invalid_quantities_and_overflow_cannot_change_stock(self) -> None:
        empty = Stock(D(0), 0)
        for qty in ("0", "-1", "NaN", "Infinity", "0.0001", "9007199254740.992"):
            with self.assertRaises(ValueError):
                receive(empty, D(qty), 10)
        for cents in (-1, True, 2**63):
            with self.assertRaises(ValueError):
                receive(empty, D(1), cents)
        with self.assertRaises(ValueError):
            receive(Stock(D("9007199254740.991"), 1), D("0.001"), 1)
        with self.assertRaises(ValueError):
            receive(Stock(D(1), 2**63 - 1), D(1), 1)
        self.assertIsNone(empty.cost_for(D(1)))

    def test_invalid_stock_and_allocation_fail_closed(self) -> None:
        for qty, value in ((D(-1), 0), (D(0), None), (D(0), 1), (D(1), -1)):
            with self.assertRaises(ValueError):
                Stock(qty, value)
        lot = Stock(D("0.001"), 2**63 - 1)
        with self.assertRaises(ValueError):
            lot.cost_for(D(0))
        with self.assertRaises(ValueError):
            lot.cost_for(D(1))
