from decimal import Decimal
from typing import Any
from unittest import TestCase

from sales.returns import allocate_return, plan_credit_return


class CreditReturnTests(TestCase):
    def test_debt_first_then_only_actual_money_moves(self) -> None:
        first = plan_credit_return(
            1250,
            outstanding=1800,
            cash_left=600,
            mpesa_left=100,
            cash=0,
            mpesa=0,
        )
        self.assertEqual((first.debt_reduction, first.money_out), (1250, 0))
        second = plan_credit_return(
            1250,
            outstanding=550,
            cash_left=600,
            mpesa_left=100,
            cash=600,
            mpesa=100,
        )
        self.assertEqual((second.debt_reduction, second.money_out), (550, 700))
        self.assertEqual((second.cash, second.mpesa), (600, 100))

    def test_rounded_residual_crosses_from_debt_to_payment(self) -> None:
        debt = 50
        cash = 30
        mobile = 20
        parts = []
        for index, (notes, mpesa) in enumerate(((0, 0), (17, 0), (13, 20))):
            share = allocate_return(Decimal(3), 100, None, Decimal(index), Decimal(1))
            plan = plan_credit_return(
                share.refund_cents,
                outstanding=debt,
                cash_left=cash,
                mpesa_left=mobile,
                cash=notes,
                mpesa=mpesa,
            )
            parts.append((plan.debt_reduction, plan.money_out))
            self.assertIsNone(share.cost_cents)
            debt -= plan.debt_reduction
            cash -= plan.cash
            mobile -= plan.mpesa
        self.assertEqual(parts, [(33, 0), (17, 17), (0, 33)])
        self.assertEqual((debt, cash, mobile), (0, 0, 0))

    def test_reject_premature_cash_wrong_split_and_exhausted_shares(self) -> None:
        for total, cash, mpesa in (
            (40, 1, 0),
            (51, 0, 0),
            (51, 2, 0),
            (90, 31, 9),
            (90, 19, 21),
            (101, 30, 20),
        ):
            with (
                self.subTest(total=total, cash=cash, mpesa=mpesa),
                self.assertRaises(ValueError),
            ):
                plan_credit_return(
                    total,
                    outstanding=50,
                    cash_left=30,
                    mpesa_left=20,
                    cash=cash,
                    mpesa=mpesa,
                )

    def test_zero_and_maximum_shares(self) -> None:
        maximum = 2**63 - 1
        for total in (0, maximum):
            plan = plan_credit_return(
                total, outstanding=maximum, cash_left=0, mpesa_left=0, cash=0, mpesa=0
            )
            self.assertEqual((plan.debt_reduction, plan.money_out), (total, 0))
        with self.assertRaises(ValueError):
            plan_credit_return(
                0, outstanding=maximum, cash_left=1, mpesa_left=0, cash=0, mpesa=0
            )

    def test_all_values_must_be_whole_nonnegative_cents(self) -> None:
        inputs = {
            "refund": 0,
            "outstanding": 0,
            "cash_left": 0,
            "mpesa_left": 0,
            "cash": 0,
            "mpesa": 0,
        }
        invalid: list[Any] = [True, False, Decimal(0), "0", -1, 2**63, None]
        for field in inputs:
            for bad in invalid:
                with (
                    self.subTest(field=field, value=bad),
                    self.assertRaises(ValueError),
                ):
                    plan_credit_return(**{**inputs, field: bad})
