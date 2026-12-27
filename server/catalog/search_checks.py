"""Real restricted-role HTTP reads against disposable products."""

from __future__ import annotations

from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import shop_scope

from .creation import create_product
from .creation_checks import details
from .runtime_checks import item

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProductSearchTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.owner = issue_tokens(User.objects.get(pk=OWNER.pk)).access
        self.staff = issue_tokens(User.objects.get(pk=STAFF.pk)).access
        self.other = issue_tokens(User.objects.get(pk=OTHER.pk)).access
        self.tag = uuid4().hex
        self.data = {
            **details(),
            "name_en": "Tea " + self.tag,
            "name_sw": "Chai " + self.tag,
            "barcode": "00" + self.tag,
            "reorder_thousandths": "9007199254740991",
        }
        self.key = create_product(OWNER, FIRST, self.data)
        create_product(OWNER, THIRD, {**self.data, "request_id": str(uuid4())})

    def get(
        self, token: str, selected_shop: UUID = FIRST, /, **params: str
    ) -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            f"/shops/{selected_shop}/products",
            params,
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + token,
        )

    def test_search_both_languages_and_exact_barcode_without_disclosure(self) -> None:
        expected = {
            key: self.data[key]
            for key in ("name_sw", "name_en", "unit", "barcode", "sell_price_cents")
        }
        expected["id"] = str(self.key)
        for term in ("tea " + self.tag, "CHAI " + self.tag, self.tag):
            reply = self.get(self.staff, q=term)
            self.assertEqual(reply.status_code, 200)
            self.assertIn("no-store", reply["Cache-Control"])
            self.assertEqual(reply.json(), {"products": [expected], "next": None})
        reply = self.get(self.owner, barcode=self.data["barcode"])
        self.assertEqual(
            reply.json(),
            {
                "products": [
                    {
                        **expected,
                        "reorder_thousandths": "9007199254740991",
                        "version": 1,
                    }
                ],
                "next": None,
            },
        )
        self.assertEqual(self.get(self.owner, barcode=self.tag).json()["products"], [])
        self.assertEqual(self.get(self.staff, q=self.tag + "%").json()["products"], [])
        self.assertEqual(self.get(self.other, q=self.tag).status_code, 404)
        self.assertTrue(revoke_access(self.staff))
        self.assertEqual(self.get(self.staff, q=self.tag).status_code, 401)

    def test_management_hint_follows_scope_even_on_an_empty_page(self) -> None:
        header = "X-Can-Manage-Products"
        missing = uuid4().hex
        for token, expected in ((self.owner, "1"), (self.staff, None)):
            for term in (missing, self.tag):
                response = self.get(token, q=term)
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.get(header), expected)
                self.assertIn("no-store", response["Cache-Control"])
                if term == missing:
                    self.assertEqual(response.json(), {"products": [], "next": None})
        self.assertEqual(self.get(self.owner, archived="1").get(header), "1")
        for denied in (
            self.get(self.other),
            self.get(self.staff, archived="1"),
            self.get(self.owner, q=""),
            self.get(""),
        ):
            self.assertGreaterEqual(denied.status_code, 400)
            self.assertNotIn(header, denied)

    def test_archived_view_requires_owner(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            row = item()
            row.name_en = self.tag
            row.is_archived = True
            row.save(force_insert=True)
        self.assertEqual(
            self.get(self.staff, q=self.tag, archived="1").status_code, 403
        )
        self.assertEqual(
            self.get(self.owner, q=self.tag, archived="1").json()["products"][0]["id"],
            str(row.pk),
        )
        for token in (self.owner, self.staff):
            active = self.get(token, q=self.tag).json()["products"]
            self.assertEqual([p["id"] for p in active], [str(self.key)])

    def test_reject_ambiguous_filters_and_body(self) -> None:
        for params in (
            {"q": ""},
            {"q": "x" * 121},
            {"q": "x\n"},
            {"barcode": ""},
            {"barcode": "a b"},
            {"barcode": "123", "q": "Milk"},
            {"cursor": ""},
            {"cursor": "x" * 513},
            {"archived": "yes"},
            {"shop": "xyz"},
        ):
            with self.subTest(params=params):
                self.assertEqual(self.get(self.owner, **params).status_code, 400)
        url = f"/shops/{FIRST}/products"
        for suffix, body in (
            ("?q=x&q=y", ""),
            ("?barcode=x&barcode=y", ""),
            ("", "{}"),
        ):
            response = self.client.generic(
                "GET",
                url + suffix,
                data=body,
                secure=True,
                HTTP_AUTHORIZATION="Bearer " + self.owner,
            )
            self.assertEqual(response.status_code, 400)

    def test_pagination_bound_to_actor_shop_and_filters(self) -> None:
        second = create_product(OWNER, FIRST, {**details(), "name_en": self.tag})
        with patch("catalog.listing.PAGE_SIZE", 1):
            first = self.get(self.owner, q=self.tag).json()
            cursor = first["next"]
            self.assertIsInstance(cursor, str)
            last = self.get(self.owner, q=self.tag, cursor=cursor).json()
            self.assertIsNone(last["next"])
            ids = [p["id"] for p in first["products"] + last["products"]]
            self.assertEqual(ids, sorted((str(self.key), str(second))))
            for reply in (
                self.get(self.owner, q=self.tag, cursor=cursor + "x"),
                self.get(self.staff, q=self.tag, cursor=cursor),
                self.get(self.owner, THIRD, q=self.tag, cursor=cursor),
                self.get(self.owner, q="Tea", cursor=cursor),
                self.get(self.owner, barcode=self.tag, cursor=cursor),
                self.get(self.owner, q=self.tag, archived="1", cursor=cursor),
            ):
                self.assertEqual(reply.status_code, 400)
