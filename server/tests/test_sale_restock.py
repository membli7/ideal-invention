from decimal import Decimal, localcontext
from unittest import TestCase

from purchases.valuation import Stock
from sales.restock import plan_restock


class RestockTests(TestCase):
    def test_restore_original_share_without_using_todays_average(self) -> None:
        result = plan_restock(
            Stock(Decimal(2), 900), Decimal(1), 101, Decimal(0), Decimal("0.5")
        )
        self.assertEqual(result.after, Stock(Decimal("2.5"), 951))
        self.assertEqual(result.reversed_cost_cents, 51)
        self.assertEqual((result.shortfall, result.reconcile_cents), (0, 0))

    def test_crossing_zero_uses_original_allocation_for_both_sides(self) -> None:
        before = Stock(Decimal(-1), None)
        together = plan_restock(before, Decimal(3), 2, Decimal(0), Decimal(2))
        self.assertEqual(together.after, Stock(Decimal(1), 0))
        self.assertEqual((together.shortfall, together.reconcile_cents), (1, 1))
        part = plan_restock(before, Decimal(3), 2, Decimal(0), Decimal(1))
        self.assertEqual(part.after, Stock(Decimal(0), 0))
        final = plan_restock(part.after, Decimal(3), 2, Decimal(1), Decimal(1))
        self.assertEqual(final.after, together.after)
        self.assertEqual(
            (
                part.reversed_cost_cents,
                final.reversed_cost_cents,
                together.reversed_cost_cents,
            ),
            (1, 0, 1),
        )

    def test_unknown_is_not_free_and_empty_has_no_remaining_value(self) -> None:
        for before, after in (
            (Stock(Decimal(1), 999), Stock(Decimal(2), None)),
            (Stock(Decimal(-1), None), Stock(Decimal(0), 0)),
            (Stock(Decimal(-2), None), Stock(Decimal(-1), None)),
            (Stock(Decimal(0), 0), Stock(Decimal(1), None)),
        ):
            result = plan_restock(before, Decimal(1), None, Decimal(0), Decimal(1))
            self.assertEqual(result.after, after)
            self.assertIsNone(result.reversed_cost_cents)
            if result.shortfall:
                self.assertIsNone(result.reconcile_cents)
        unknown = plan_restock(
            Stock(Decimal(2), None), Decimal(1), 120, Decimal(0), Decimal(1)
        )
        self.assertEqual(unknown.after, Stock(Decimal(3), None))
        self.assertEqual(unknown.reversed_cost_cents, 120)
        free = plan_restock(Stock(Decimal(0), 0), Decimal(1), 0, Decimal(0), Decimal(1))
        self.assertEqual(free.after, Stock(Decimal(1), 0))

    def test_partitions_clear_the_same_shortfall_without_losing_cents(self) -> None:
        with localcontext() as ctx:
            ctx.prec = 3
            for value in (1, 2, 101, 2**63 - 1):
                start = Stock(Decimal("-0.006"), None)
                whole = plan_restock(
                    start, Decimal("0.017"), value, Decimal(0), Decimal("0.017")
                )
                for size in range(1, 18):
                    before = start
                    done = cost = covered = 0
                    while done < 17:
                        step = min(17 - done, size)
                        change = plan_restock(
                            before,
                            Decimal("0.017"),
                            value,
                            Decimal(f"{done}e-3"),
                            Decimal(f"{step}e-3"),
                        )
                        if (
                            change.reversed_cost_cents is None
                            or change.reconcile_cents is None
                        ):
                            self.fail("Known original cost was lost")
                        cost += change.reversed_cost_cents
                        covered += change.reconcile_cents
                        done += step
                        before = change.after
                    self.assertEqual(
                        (before, cost, covered),
                        (whole.after, value, whole.reconcile_cents),
                    )

    def test_invalid_quantity_over_return_and_overflow(self) -> None:
        for opening, cents, qty in (
            ("1", 1, "0"),
            ("1", 1, "0.0001"),
            ("1", 1, "1.1"),
            ("1", 2**63 - 1, "1"),
            ("9007199254740.991", 1, "0.001"),
        ):
            with self.assertRaises(ValueError):
                plan_restock(
                    Stock(Decimal(opening), cents),
                    Decimal(1),
                    101,
                    Decimal(0),
                    Decimal(qty),
                )
