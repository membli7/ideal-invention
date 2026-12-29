from decimal import Decimal as D
from unittest import TestCase

from purchases.valuation import Stock, adjust


class AdjustmentValues(TestCase):
    def test_loss_rounds_once_and_complete_depletion_takes_residual(self) -> None:
        lot = Stock(D(1), 101)
        for reason in ("damage", "expiry", "theft"):
            half = adjust(lot, reason, D("0.5"))
            self.assertEqual(half, Stock(D("0.5"), 50))
            self.assertEqual(adjust(half, reason, D("0.5")), Stock(D(0), 0))
        self.assertEqual(adjust(lot, "count", D("0.5")), Stock(D("0.5"), 50))
        self.assertEqual(adjust(lot, "count", D(1)), lot)

    def test_unknown_balance_new_units_and_shortfalls(self) -> None:
        unknown = Stock(D(1), None)
        self.assertEqual(adjust(unknown, "damage", D("0.5")), Stock(D("0.5"), None))
        self.assertEqual(adjust(unknown, "count", D(0)), Stock(D(0), 0))
        self.assertEqual(adjust(Stock(D(1), 0), "count", D(2)), Stock(D(2), None))
        self.assertEqual(adjust(Stock(D(1), 1), "theft", D(2)), Stock(D(-1), None))
        self.assertEqual(
            adjust(Stock(D(-1), None), "count", D("0.25")), Stock(D("0.25"), None)
        )

    def test_bad_reason_and_imprecise_or_invalid_quantities(self) -> None:
        for reason, qty in (
            ("sale", "1"),
            ("damage", "0"),
            ("expiry", "1.0001"),
            ("count", "-1"),
            ("count", "Infinity"),
        ):
            with self.assertRaises(ValueError):
                adjust(Stock(D(1), 10), reason, D(qty))
