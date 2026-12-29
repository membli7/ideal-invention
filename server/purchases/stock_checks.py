"""Stock pages use current snapshots without exposing valuation to staff."""

from __future__ import annotations

from decimal import Decimal
from itertools import count
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.db import connection
from django.test import SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.changes import change_staff
from shops.creation import create_shop
from shops.permissions import Action
from shops.scope import shop_scope

from .adjustments import adjust_stock
from .models import StockMovement
from .orders import place_order
from .receiving import receive_order

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

numbers = count()


@override_settings(ALLOWED_HOSTS=["testserver"])
class StockTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.owner = User.objects.create_user("0740" + str(next(numbers)).zfill(6))
        self.staff = User.objects.create_user(
            "0741" + str(self.owner.phone_normalized[-6:])
        )
        self.shop = create_shop(self.owner, uuid4(), "Store")
        self.foreign = create_shop(self.owner, uuid4(), "Other")
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.token = issue_tokens(self.owner).access
        self.bearer = issue_tokens(self.staff).access

    def get(
        self, token: str, shop: UUID | None = None, **params: str
    ) -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            f"/shops/{shop or self.shop}/stock",
            params,
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + token,
        )

    def add(self) -> UUID:
        return create_product(
            self.owner, self.shop, {**details(), "reorder_thousandths": "1000"}
        )

    def test_low_includes_threshold_no_history_and_negative_excludes_archived(
        self,
    ) -> None:
        empty, negative, threshold, high, archived = [self.add() for _ in range(5)]
        change_product(
            self.owner,
            self.shop,
            archived,
            {"request_id": str(uuid4()), "version": "1"},
            archive=True,
        )
        create_product(self.owner, self.foreign, details())
        order = place_order(
            self.owner,
            self.shop,
            uuid4(),
            None,
            [
                {
                    "product_id": str(threshold),
                    "unit": "kg",
                    "cost_cents": "901",
                    "quantity_thousandths": "1000",
                }
            ],
        )
        receive_order(self.owner, self.shop, uuid4(), order)
        adjust_stock(
            self.owner, self.shop, uuid4(), negative, "kg", 0, "theft", Decimal("0.125")
        )
        adjust_stock(self.owner, self.shop, uuid4(), high, "kg", 0, "count", Decimal(2))
        reply = self.get(self.token, low="1")
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        rows = {r["id"]: r for r in reply.json()["stock"]}
        self.assertEqual(set(rows), {str(x) for x in (empty, negative, threshold)})
        self.assertEqual(rows[str(empty)]["value_cents"], "0")
        self.assertEqual(rows[str(empty)]["sequence"], "0")
        self.assertTrue(rows[str(negative)]["negative"])
        self.assertEqual(rows[str(negative)]["quantity_thousandths"], "-125")
        self.assertIsNone(rows[str(negative)]["value_cents"])
        self.assertEqual(rows[str(threshold)]["value_cents"], "901")
        self.assertEqual(rows[str(threshold)]["reorder_thousandths"], "1000")
        self.assertEqual(rows[str(threshold)]["sequence"], "1")
        full = self.get(self.token).json()["stock"]
        self.assertEqual(len(full), 4)
        self.assertIsNone(next(r for r in full if r["id"] == str(high))["value_cents"])
        self.assertEqual(self.get(self.bearer, low="1").status_code, 403)
        staff = self.get(self.bearer).json()["stock"]
        self.assertEqual(len(staff), 4)
        for row in staff:
            self.assertEqual(
                set(row),
                {
                    "id",
                    "name_en",
                    "name_sw",
                    "unit",
                    "sell_price_cents",
                    "quantity_thousandths",
                    "negative",
                },
            )
        self.assertEqual(
            next(r for r in staff if r["id"] == str(threshold))["quantity_thousandths"],
            "1000",
        )
        self.assertEqual(
            next(r for r in staff if r["id"] == str(negative))["quantity_thousandths"],
            "-125",
        )
        adjust_stock(
            self.owner, self.shop, uuid4(), threshold, "kg", 1, "count", Decimal(3)
        )
        self.assertNotIn(
            str(threshold),
            [r["id"] for r in self.get(self.token, low="1").json()["stock"]],
        )

    def test_scope_revocation_and_input(self) -> None:
        self.assertEqual(self.get(self.bearer, self.foreign).status_code, 404)
        self.assertEqual(self.get(self.token, low="yes").status_code, 400)
        self.assertEqual(self.get(self.token, shop_id=str(self.shop)).status_code, 400)
        self.assertEqual(self.get(self.token, cursor="").status_code, 400)
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        self.assertEqual(self.get(self.bearer).status_code, 404)
        self.assertTrue(revoke_access(self.token))
        self.assertEqual(self.get(self.token).status_code, 401)

    def test_cursor_binds_user_shop_and_filter(self) -> None:
        ids = sorted(str(self.add()) for _ in range(51))
        page = self.get(self.token, low="1").json()
        cursor = page["next"]
        self.assertTrue(cursor)
        self.assertEqual([r["id"] for r in page["stock"]], ids[:50])
        last = self.get(self.token, low="1", cursor=cursor).json()
        self.assertEqual([r["id"] for r in last["stock"]], ids[50:])
        self.assertIsNone(last["next"])
        self.assertEqual(self.get(self.token, cursor=cursor).status_code, 400)
        self.assertEqual(
            self.get(self.token, self.foreign, low="1", cursor=cursor).status_code, 400
        )
        self.assertEqual(
            self.get(self.token, low="1", cursor=cursor + "x").status_code, 400
        )
        other = self.get(self.bearer).json()["next"]
        self.assertEqual(self.get(self.token, cursor=other).status_code, 400)

    def test_quantity_projection_only_for_active_attendant_in_one_shop(self) -> None:
        local = self.add()
        foreign = create_product(self.owner, self.foreign, details())
        for shop, product in ((self.shop, local), (self.foreign, foreign)):
            adjust_stock(
                self.owner, shop, uuid4(), product, "kg", 0, "count", Decimal("1.125")
            )

        def read(pk: UUID) -> object:
            with connection.cursor() as cursor:
                cursor.execute("SELECT public.attendant_quantity(%s)", [pk])
                return cursor.fetchone()[0]

        self.assertIsNone(read(local))
        with shop_scope(self.staff, self.shop, Action.VIEW_SHOP):
            self.assertEqual(read(local), Decimal("1.125"))
            self.assertIsNone(read(foreign))
            self.assertFalse(StockMovement.objects.filter(shop_id=self.shop).exists())
        change_product(
            self.owner,
            self.shop,
            local,
            {"version": "1", "request_id": str(uuid4())},
            archive=True,
        )
        with shop_scope(self.staff, self.shop, Action.VIEW_SHOP):
            self.assertIsNone(read(local))
        self.assertIsNone(read(local))
