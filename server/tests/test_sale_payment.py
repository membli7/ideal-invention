from decimal import Decimal
from typing import Any
from unittest import TestCase
from uuid import uuid4

from purchases.valuation import Stock
from sales.payment import settle
from sales.pricing import amount_sale, price_item
from shops.models import Membership


class PaymentTests(TestCase):
    def test_credit_and_split_leave_revenue_and_cost_unchanged(self) -> None:
        customer = uuid4()
        line = price_item(Stock(Decimal(5), 65000), 20000, Decimal(2))
        for cash, mpesa, debt in (
            (0, 0, 40000),
            (22000, 10000, 8000),
            (40000, 0, 0),
            (0, 40000, 0),
        ):
            result = settle(
                (line,),
                Membership.Role.OWNER,
                cash=cash,
                mpesa=mpesa,
                credit=debt,
                customer_id=customer if debt else None,
            )
            self.assertEqual(result.revenue_cents, 40000)
            self.assertEqual(result.cost_cents, 26000)
            self.assertEqual(result.received_cents, cash + mpesa)
            self.assertEqual(result.credit_cents, debt)
            self.assertEqual(result.customer_id, customer if debt else None)

    def test_known_portion_survives_unknown_cost(self) -> None:
        known = price_item(Stock(Decimal(1), 101), 200, Decimal(1))
        missing = price_item(Stock(Decimal(1), None), 200, Decimal(1))
        result = settle((known, missing), Membership.Role.ATTENDANT, cash=399, mpesa=1)
        self.assertIsNone(result.cost_cents)
        self.assertEqual(result.known_cost_cents, 101)
        self.assertEqual(result.unknown_revenue_cents, 200)
        self.assertEqual(result.unitemised_cents, 0)
        quick = settle((amount_sale(57),), Membership.Role.ATTENDANT, mpesa=57)
        self.assertIsNone(quick.cost_cents)
        self.assertEqual(quick.unitemised_cents, 57)
        self.assertEqual(quick.unknown_revenue_cents, 57)

    def test_credit_and_discount_require_owner(self) -> None:
        line = price_item(Stock(Decimal(1), 101), 200, Decimal(1), discount_cents=25)
        with self.assertRaises(PermissionError):
            settle((line,), Membership.Role.ATTENDANT, cash=175)
        self.assertEqual(
            settle((line,), Membership.Role.OWNER, cash=175).revenue_cents, 175
        )
        with self.assertRaises(PermissionError):
            settle(
                (amount_sale(25),),
                Membership.Role.ATTENDANT,
                credit=25,
                customer_id=uuid4(),
            )
        with self.assertRaises(PermissionError):
            settle((amount_sale(25),), "invalid", cash=25)

    def test_no_implicit_debt_overpayment_or_mixed_amounts(self) -> None:
        owner = Membership.Role.OWNER
        line = amount_sale(90)
        for amount in (0, 89, 91):
            with self.assertRaises(ValueError):
                settle((line,), owner, cash=amount)
        with self.assertRaises(ValueError):
            settle((line,), owner, credit=90)
        with self.assertRaises(ValueError):
            bad_id: Any = uuid4().hex
            settle((line,), owner, credit=90, customer_id=bad_id)
        with self.assertRaises(ValueError):
            settle((line,), owner, cash=90, customer_id=uuid4())
        with self.assertRaises(ValueError):
            settle((line, line), owner, cash=180)
        with self.assertRaises(ValueError):
            settle((), owner)
        bad: list[Any] = [True, False, "0", Decimal(0), -1, 2**63, None]
        for raw in bad:
            with self.assertRaises(ValueError):
                settle((line,), owner, cash=raw, mpesa=90)

    def test_zero_revenue_does_not_hide_unknown_cost_or_create_empty_sale(self) -> None:
        owner = Membership.Role.OWNER
        free = price_item(Stock(Decimal(1), None), 10, Decimal(1), discount_cents=10)
        known = price_item(Stock(Decimal(1), 0), 10, Decimal(1))
        sale = settle((free, known), owner, cash=10)
        self.assertIsNone(sale.cost_cents)
        self.assertEqual(sale.unknown_revenue_cents, 0)
        self.assertEqual(settle((known,), owner, cash=10).cost_cents, 0)
        with self.assertRaises(ValueError):
            settle((free,), owner)

    def test_basket_overflow_even_when_individual_amounts_fit(self) -> None:
        owner = Membership.Role.OWNER
        expensive = price_item(Stock(Decimal(1), 2**62), 1, Decimal(1))
        with self.assertRaises(ValueError):
            settle((expensive, expensive), owner, cash=2)
        huge = price_item(Stock(Decimal(1024), 0), 2**52, Decimal(1024))
        with self.assertRaises(ValueError):
            settle((huge, huge), owner, cash=2**62, mpesa=2**62)
