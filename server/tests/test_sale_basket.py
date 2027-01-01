from decimal import Decimal
from typing import Any
from unittest import TestCase
from uuid import UUID, uuid4

from purchases.valuation import Stock
from sales.basket import Snapshot, parse_basket, price_basket
from shops.creation import RequestConflict
from shops.models import Membership
from shops.scope import ShopNotVisible


def item(product: UUID, qty: str = "500", discount: str = "0") -> dict[str, str]:
    return {
        "product_id": str(product),
        "unit": "kg",
        "quantity_thousandths": qty,
        "discount_cents": discount,
    }


class BasketTests(TestCase):
    def setUp(self) -> None:
        self.a, self.b = sorted((uuid4(), uuid4()))
        self.owner = Membership.Role.OWNER
        self.staff = Membership.Role.ATTENDANT
        self.snapshots = {
            self.a: Snapshot("kg", 101, Stock(Decimal(1), 81)),
            self.b: Snapshot("kg", 200, Stock(Decimal(0), 0)),
        }

    def test_owner_credit_preserves_discount_and_unresolved_cost(self) -> None:
        customer = uuid4()
        lines = parse_basket(
            [item(self.a, "500", "1"), item(self.b, "2000")], self.owner
        )
        for cash, mpesa, credit in ((0, 0, 450), (100, 149, 201)):
            basket = price_basket(
                lines,
                self.snapshots,
                self.owner,
                cash=cash,
                mpesa=mpesa,
                credit=credit,
                customer_id=customer,
            )
            tender = basket.settlement
            self.assertEqual(tender.customer_id, customer)
            self.assertEqual(tender.revenue_cents, 450)
            self.assertEqual(tender.received_cents, cash + mpesa)
            self.assertEqual(tender.credit_cents, credit)
            self.assertEqual(tender.known_cost_cents, 41)
            self.assertIsNone(tender.cost_cents)
            self.assertEqual(tender.unknown_revenue_cents, 400)
            self.assertTrue(basket.lines[1].price.negative_stock)

    def test_basket_credit_requires_owner_exact_total_and_customer(self) -> None:
        lines = parse_basket([item(self.a)], self.owner)
        customer = uuid4()
        with self.assertRaises(PermissionError):
            price_basket(
                lines, self.snapshots, self.staff, credit=51, customer_id=customer
            )
        for cash, credit, key in (
            (0, 51, None),
            (0, 51, UUID(int=1)),
            (51, 0, customer),
            (1, 49, customer),
            (2, 50, customer),
            (50, True, customer),
        ):
            with self.assertRaises(ValueError):
                price_basket(
                    lines,
                    self.snapshots,
                    self.owner,
                    cash=cash,
                    credit=credit,
                    customer_id=key,
                )

    def test_order_independent_snapshot_cost_and_split(self) -> None:
        raw = [item(self.b, "2000"), item(self.a, "500", "1")]
        lines = parse_basket(raw, self.owner)
        self.assertEqual(lines, parse_basket(raw[::-1], self.owner))
        raw[0]["quantity_thousandths"] = "5"
        basket = price_basket(lines, self.snapshots, self.owner, cash=201, mpesa=249)
        first, last = basket.lines
        self.assertEqual((first.product_id, last.product_id), (self.a, self.b))
        self.assertEqual(first.quantity, Decimal("0.500"))
        self.assertEqual(first.unit_price_cents, 101)
        self.assertEqual(first.price.revenue_cents, 50)
        self.assertEqual(first.price.after, Stock(Decimal("0.500"), 40))
        self.assertTrue(last.price.negative_stock)
        self.assertEqual(basket.settlement.known_cost_cents, 41)
        self.assertIsNone(basket.settlement.cost_cents)
        self.assertEqual(basket.settlement.unknown_revenue_cents, 400)
        self.assertEqual(basket.settlement.unitemised_cents, 0)

    def test_reject_repeated_products_before_rounding_and_invalid_input(self) -> None:
        row = item(self.a)
        invalid: list[Any] = [
            None,
            [],
            {},
            [None],
            [row, row],
            [row, item(self.a, "1", "1")],
            [item(uuid4()) for _ in range(101)],
        ]
        for field in (
            "cost_cents",
            "sell_price_cents",
            "shop_id",
            "revenue_cents",
            "after_quantity",
            "role",
        ):
            invalid.append([{**row, field: "1"}])
        for name, values in {
            "product_id": ["x", str(UUID(int=0)), self.a.hex, 1],
            "unit": ["", " kg", "kg\n", "x" * 33, 1],
            "quantity_thousandths": [
                "0",
                1,
                True,
                "01",
                "9007199254740992",
                "1.5",
                "-1",
            ],
            "discount_cents": [False, 1, "-1", "00", "1\n", "١", "9223372036854775808"],
        }.items():
            for value in values:
                invalid.append([{**row, name: value}])
        for bad in invalid:
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                parse_basket(bad, self.owner)
        self.assertEqual(
            len(parse_basket([item(uuid4()) for _ in range(100)], self.staff)), 100
        )

    def test_attendant_cannot_discount_even_if_role_changes(self) -> None:
        raw = [item(self.a, "500", "1")]
        with self.assertRaises(PermissionError):
            parse_basket(raw, self.staff)
        with self.assertRaises(PermissionError):
            parse_basket([item(self.a)], "unknown")
        with self.assertRaises(PermissionError):
            price_basket(
                parse_basket(raw, self.owner), self.snapshots, self.staff, cash=50
            )

    def test_missing_product_unit_change_and_wrong_tender(self) -> None:
        lines = parse_basket([item(self.a)], self.staff)
        with self.assertRaises(ShopNotVisible):
            price_basket(lines, {}, self.staff, cash=51)
        with self.assertRaises(ValueError):
            price_basket(lines, self.snapshots, self.staff, cash=50)
        self.snapshots[self.a] = Snapshot("bag", 101, Stock(Decimal(1), 81))
        with self.assertRaises(RequestConflict):
            price_basket(lines, self.snapshots, self.staff, cash=51)

    def test_last_basis_and_owner_discount_over_gross(self) -> None:
        self.snapshots[self.b] = Snapshot(
            "kg", 200, Stock(Decimal(-1), None), Stock(Decimal(3), 101)
        )
        lines = parse_basket([item(self.b, "2000")], self.staff)
        basket = price_basket(lines, self.snapshots, self.staff, mpesa=400)
        self.assertEqual(basket.settlement.cost_cents, 67)
        self.assertEqual(basket.lines[0].price.after, Stock(Decimal(-3), None))
        with self.assertRaises(ValueError):
            price_basket(
                parse_basket([item(self.a, "500", "52"), item(self.b)], self.owner),
                self.snapshots,
                self.owner,
                cash=99,
            )

    def test_internal_repeated_snapshot_and_role_loss(self) -> None:
        lines = parse_basket([item(self.a)], self.staff)
        with self.assertRaises(ValueError):
            price_basket(lines + lines, self.snapshots, self.staff, cash=102)
        with self.assertRaises(PermissionError):
            price_basket(lines, {}, "removed", cash=51)
