from decimal import Decimal, localcontext
from typing import Any
from unittest import TestCase

from sales.returns import allocate_return


class ReturnTests(TestCase):
    def test_partial_refunds_use_discounted_revenue_and_stored_cost(self) -> None:
        parts = [
            allocate_return(Decimal(3), 100, 101, Decimal(i), Decimal(1))
            for i in range(3)
        ]
        self.assertEqual([p.refund_cents for p in parts], [33, 34, 33])
        self.assertEqual([p.cost_cents for p in parts], [34, 33, 34])
        self.assertEqual(
            [p.remaining for p in parts], [Decimal(2), Decimal(1), Decimal(0)]
        )

    def test_half_cent_and_last_remainder(self) -> None:
        first = allocate_return(Decimal(1), 101, 1, Decimal(0), Decimal("0.500"))
        last = allocate_return(Decimal(1), 101, 1, Decimal("0.500"), Decimal("0.500"))
        self.assertEqual((first.refund_cents, first.cost_cents), (51, 1))
        self.assertEqual((last.refund_cents, last.cost_cents), (50, 0))

    def test_unknown_cost_survives_and_a_free_line_can_return_stock(self) -> None:
        for cost in (None, 0, 99):
            refund = allocate_return(
                Decimal("0.001"), 0, cost, Decimal(0), Decimal("0.001")
            )
            self.assertEqual(refund.refund_cents, 0)
            self.assertEqual(refund.cost_cents, cost)

    def test_partitions_never_over_refund(self) -> None:
        with localcontext() as ctx:
            ctx.prec = 3
            for total in (1, 5, 77, 2**63 - 1):
                for step in range(1, 18):
                    revenue = cost = done = 0
                    while done < 17:
                        units = min(step, 17 - done)
                        piece = allocate_return(
                            Decimal("0.017"),
                            total,
                            total - 1,
                            Decimal(f"{done}e-3"),
                            Decimal(f"{units}e-3"),
                        )
                        self.assertIsNotNone(piece.cost_cents)
                        revenue += piece.refund_cents
                        cost += int(piece.cost_cents or 0)
                        self.assertLessEqual(revenue, total)
                        self.assertLessEqual(cost, total - 1)
                        done += units
                    self.assertEqual((revenue, cost), (total, total - 1))

    def test_invalid_or_excessive_quantities_and_amounts(self) -> None:
        bad: list[Any] = [True, -1, 2**63, "1", Decimal(1)]
        for cents in bad:
            with self.assertRaises(ValueError):
                allocate_return(Decimal(1), cents, None, Decimal(0), Decimal(1))
            with self.assertRaises(ValueError):
                allocate_return(Decimal(1), 100, cents, Decimal(0), Decimal(1))
        for sold, previous, qty in (
            ("0", "0", "1"),
            ("2", "1", "1.001"),
            ("1", "-1", "1"),
            ("2", "0", "0"),
            ("2", "0", "-1"),
            ("Infinity", "0", "1"),
            ("1", "NaN", "1"),
            ("1", "0", "0.0001"),
            ("9007199254740.992", "0", "1"),
        ):
            with self.assertRaises(ValueError):
                allocate_return(Decimal(sold), 100, 50, Decimal(previous), Decimal(qty))
