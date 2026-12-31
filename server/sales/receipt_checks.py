"""Read only the original customer-facing sale values under the app role."""

from unittest import TestCase
from uuid import uuid4

from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .amounts import record_amount
from .models import Sale
from .posting import record_items
from .receipts import receipt


class ReceiptTests(TestCase):
    def test_amount_owner_and_attendant_visibility(self) -> None:
        key = record_amount(OWNER, FIRST, uuid4(), 321, mpesa=321)
        data = receipt(OWNER, FIRST, key)
        self.assertEqual(data["kind"], "amount")
        self.assertEqual(data["lines"], [])
        self.assertEqual(data["total_cents"], "321")
        self.assertEqual(data["mpesa_cents"], "321")
        for actor, shop in ((STAFF, FIRST), (OTHER, THIRD), (OWNER, THIRD)):
            with self.assertRaises(ShopNotVisible):
                receipt(actor, shop, key)
        with self.assertRaises(ShopNotVisible):
            receipt(OWNER, FIRST, uuid4())

    def test_original_values_after_edit_and_replay(self) -> None:
        item = create_product(OWNER, FIRST, details())
        row = {
            "product_id": str(item),
            "quantity_thousandths": "500",
            "discount_cents": "0",
            "unit": "kg",
        }
        key = record_items(STAFF, FIRST, uuid4(), [row], cash=275, mpesa=1000)
        change_product(
            OWNER,
            FIRST,
            item,
            {
                **details(),
                "version": "1",
                "sell_price_cents": "1",
                "name_en": "Changed",
                "name_sw": "Badiliko",
            },
        )
        record_items(STAFF, FIRST, key, [row], cash=275, mpesa=1000)
        data = receipt(STAFF, FIRST, key)
        self.assertEqual(receipt(OWNER, FIRST, key), data)
        self.assertEqual(
            set(data),
            {
                "id",
                "kind",
                "sold_at",
                "lines",
                "cash_cents",
                "mpesa_cents",
                "total_cents",
            },
        )
        self.assertEqual(data["id"], str(key))
        self.assertEqual(data["kind"], "items")
        self.assertEqual(data["total_cents"], "1275")
        self.assertEqual(
            data["lines"],
            [
                {
                    **row,
                    "name_en": "Tea",
                    "name_sw": "Chai",
                    "unit_price_cents": "2550",
                    "revenue_cents": "1275",
                }
            ],
        )
        with self.assertRaises(ShopNotVisible):
            receipt(OTHER, THIRD, key)

    def test_direct_insert_cannot_forge_a_receipt_or_expose_cost(self) -> None:
        item = create_product(OWNER, FIRST, details())
        row = {
            "product_id": str(item),
            "quantity_thousandths": "1000",
            "discount_cents": "50",
            "unit": "kg",
        }
        key = uuid4()
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            Sale.objects.create(
                id=key,
                shop_id=FIRST,
                actor=actor,
                items=[row],
                cash_cents=2500,
                mpesa_cents=0,
                receipt_lines=[{"cost_cents": "0", "name_en": "Changed"}],
            )
        self.assertEqual(
            receipt(OWNER, FIRST, key)["lines"],
            [
                {
                    **row,
                    "name_en": "Tea",
                    "name_sw": "Chai",
                    "unit_price_cents": "2550",
                    "revenue_cents": "2500",
                }
            ],
        )
        with self.assertRaises(ShopNotVisible):
            receipt(STAFF, FIRST, key)
