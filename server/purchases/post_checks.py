"""Run the receiving workflow through authenticated HTTP with enforced CSRF."""

from __future__ import annotations

import json
from itertools import count
from typing import TYPE_CHECKING
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.changes import change_staff
from shops.creation import create_shop

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

numbers = count()


def fresh() -> str:
    return str(uuid4())


@override_settings(ALLOWED_HOSTS=["testserver"])
class PurchaseHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.owner, self.staff, self.other = [
            User.objects.create_user("0750" + str(next(numbers)).zfill(6))
            for _ in range(3)
        ]
        self.token, self.bearer, self.outside = [
            issue_tokens(user).access for user in (self.owner, self.staff, self.other)
        ]
        self.shop = create_shop(self.owner, uuid4(), "Store")
        self.base = f"/shops/{self.shop}/"
        self.member = change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.product = str(create_product(self.owner, self.shop, details()))
        self.line = {
            "product_id": self.product,
            "unit": "kg",
            "cost_cents": "121",
            "quantity_thousandths": "1500",
        }
        self.purchase = {"request_id": fresh(), "supplier_id": "", "lines": [self.line]}
        self.assign = {
            "request_id": fresh(),
            "purchase_id": self.purchase["request_id"],
            "recipient_id": str(self.member),
        }
        self.confirm = {
            "request_id": fresh(),
            "assignment_id": self.assign["request_id"],
            "quantities": {self.product: "1500"},
        }
        self.receive = {
            "request_id": fresh(),
            "purchase_id": self.purchase["request_id"],
        }
        self.reverse = {"request_id": fresh(), "receipt_id": self.confirm["request_id"]}
        self.adjust = {
            "request_id": fresh(),
            "product_id": self.product,
            "unit": "kg",
            "sequence": "0",
            "reason": "count",
            "quantity_thousandths": "250",
        }

    def post(
        self, path: str, body: object, token: str | None = None
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        return self.client.post(
            path if path.startswith("/") else self.base + path,
            body,
            secure=True,
            content_type="application/json",
            headers=headers,
        )

    def test_end_to_end_and_retries_return_only_ids(self) -> None:
        for path, data, token in (
            ("purchases", self.purchase, self.token),
            ("delivery-assignments", self.assign, self.token),
            ("receipts-of-stock", self.confirm, self.bearer),
            ("receipt-reversals", self.reverse, self.token),
            ("adjustments", {**self.adjust, "sequence": "2"}, self.token),
        ):
            for _ in range(2):
                reply = self.post(path, data, token)
                self.assertEqual(reply.status_code, 201)
                self.assertEqual(reply.json(), {"id": data["request_id"]})
                self.assertIn("no-store", reply["Cache-Control"])
        conflict = self.post(
            "receipts-of-stock",
            {**self.confirm, "quantities": {self.product: "1"}},
            self.bearer,
        )
        self.assertEqual((conflict.status_code, conflict.content), (409, b""))
        self.assertEqual(
            self.post("receipts-of-stock", self.receive, self.token).status_code, 409
        )
        self.assertEqual(
            self.post("adjustments", self.adjust, self.token).status_code, 409
        )

    def test_browser_owner_receives_without_assignment(self) -> None:
        sms = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": fresh()}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(self.post("/auth/otp/request", proof).status_code, 202)
            proof.update(code=sms.messages[-1].code, attempt_id=fresh())
            self.assertEqual(self.post("/auth/otp/verify", proof).status_code, 204)
        self.assertEqual(self.post("purchases", self.purchase).status_code, 201)
        self.assertEqual(self.post("receipts-of-stock", self.receive).status_code, 201)
        self.assertEqual(
            self.post("receipts-of-stock", self.receive, self.token).status_code, 401
        )

    def test_every_write_enforces_role_scope_and_strict_payload(self) -> None:
        for path, body, denied in (
            ("purchases", self.purchase, 403),
            ("delivery-assignments", self.assign, 403),
            ("receipts-of-stock", self.receive, 404),
            ("receipt-reversals", self.reverse, 403),
            ("adjustments", self.adjust, 403),
        ):
            with self.subTest(path=path):
                self.assertEqual(self.post(path, body, self.outside).status_code, 404)
                self.assertEqual(self.post(path, body, self.bearer).status_code, denied)
                for invalid in (
                    {**body, "shop_id": str(self.shop)},
                    {**body, "request_id": "bad"},
                ):
                    self.assertEqual(
                        self.post(path, invalid, self.token).status_code, 400
                    )
                self.assertEqual(
                    self.post(path + "?extra=1", body, self.token).status_code, 400
                )
        self.assertEqual(
            self.post("receipts-of-stock", self.confirm, self.token).status_code, 403
        )
        self.assertTrue(revoke_access(self.token))
        self.assertEqual(
            self.post("purchases", self.purchase, self.token).status_code, 401
        )

    def test_invalid_nested_data_never_accepted(self) -> None:
        repeated = json.dumps(self.purchase).replace(
            '"cost_cents":', '"cost_cents":"1","cost_cents":'
        )
        for payload in (
            repeated,
            {**self.purchase, "lines": [{**self.line, "cost_cents": 1}]},
            {**self.purchase, "lines": []},
            {**self.purchase, "supplier_id": "unknown"},
            {**self.purchase, "lines": [False]},
            {**self.purchase, "lines": "no"},
            {**self.purchase, "lines": [{**self.line, "unit": []}]},
            "[]",
            b"xxxx",
        ):
            self.assertEqual(
                self.post("purchases", payload, self.token).status_code, 400
            )
        self.assertEqual(
            self.post("purchases", "x" * 65537, self.token).status_code, 413
        )
        for invalid in (
            {**self.confirm, "quantities": {self.product: 1500}},
            {**self.confirm, "quantities": {}},
            {**self.confirm, "quantities": []},
            {**self.confirm, "purchase_id": fresh()},
        ):
            self.assertEqual(
                self.post("receipts-of-stock", invalid, self.bearer).status_code, 400
            )
        for change in (
            {"quantity_thousandths": "0.1"},
            {"reason": "sale"},
            {"reason": ["count"]},
            {"sequence": "-1"},
            {"product_id": "bad"},
        ):
            self.assertEqual(
                self.post(
                    "adjustments", {**self.adjust, **change}, self.token
                ).status_code,
                400,
            )

    def test_wrong_media_type_rejected_before_writing(self) -> None:
        response = self.client.post(
            self.base + "purchases",
            json.dumps(self.purchase),
            secure=True,
            content_type="text/plain",
            headers={
                "Origin": "https://testserver",
                "X-CSRFToken": self.client.cookies["csrftoken"].value,
                "Authorization": "Bearer " + self.token,
            },
        )
        self.assertEqual((response.status_code, response.content), (415, b""))

    def deliveries(self, token: str, query: str = "") -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            self.base + "deliveries" + query,
            secure=True,
            headers={"Authorization": "Bearer " + token},
        )

    def test_personal_delivery_list_only_quantities_and_own_confirmation(self) -> None:
        self.assertEqual(
            self.post("purchases", self.purchase, self.token).status_code, 201
        )
        self.assertEqual(
            self.post("delivery-assignments", self.assign, self.token).status_code, 201
        )
        entry = {
            "id": self.assign["request_id"],
            "items": [
                {
                    "product_id": self.product,
                    "unit": "kg",
                    "quantity_thousandths": "1500",
                }
            ],
            "confirmed_by_me": False,
        }
        expected = {"deliveries": [entry], "next": None}
        reply = self.deliveries(self.bearer)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        self.assertEqual(reply.json(), expected)
        self.assertEqual(
            self.post("receipts-of-stock", self.confirm, self.bearer).status_code, 201
        )
        # The extended cost for 1.500 kg is 121 cents in total.
        stock = self.client.get(
            self.base + "stock",
            secure=True,
            headers={"Authorization": "Bearer " + self.token},
        ).json()["stock"]
        self.assertEqual(len(stock), 1)
        self.assertEqual(stock[0]["quantity_thousandths"], "1500")
        self.assertEqual(stock[0]["value_cents"], "121")
        entry["confirmed_by_me"] = True
        self.assertEqual(self.deliveries(self.bearer).json(), expected)
        self.assertEqual(self.deliveries(self.token).status_code, 403)
        self.assertEqual(self.deliveries(self.outside).status_code, 404)
        change_staff(self.owner, self.shop, uuid4(), self.other.pk, True)
        empty: dict[str, object] = {"deliveries": [], "next": None}
        self.assertEqual(self.deliveries(self.outside).json(), empty)
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        self.assertEqual(self.deliveries(self.bearer).status_code, 404)
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.assertEqual(self.deliveries(self.bearer).json(), empty)

    def test_delivery_cursor_bound_to_membership_and_rejects_bad_input(self) -> None:
        from unittest.mock import patch

        for suffix in ("?cursor=no", "?cursor=", "?cursor=a&cursor=b", "?all=1"):
            self.assertEqual(self.deliveries(self.bearer, suffix).status_code, 400)
        keys = sorted([fresh(), fresh()])
        for key in keys:
            order = {**self.purchase, "request_id": fresh()}
            assignment = {
                **self.assign,
                "purchase_id": order["request_id"],
                "request_id": key,
            }
            self.assertEqual(self.post("purchases", order, self.token).status_code, 201)
            self.assertEqual(
                self.post("delivery-assignments", assignment, self.token).status_code,
                201,
            )
        with patch("purchases.assignments.PAGE_SIZE", 1):
            first = self.deliveries(self.bearer).json()
            self.assertEqual([row["id"] for row in first["deliveries"]], keys[:1])
            query = "?cursor=" + first["next"]
            second = self.deliveries(self.bearer, query).json()
            self.assertEqual([row["id"] for row in second["deliveries"]], keys[1:])
            self.assertIsNone(second["next"])
            change_staff(self.owner, self.shop, uuid4(), self.other.pk, True)
            self.assertEqual(self.deliveries(self.outside, query).status_code, 400)
            self.assertEqual(self.deliveries(self.bearer, query + "0").status_code, 400)

    def history(self, token: str, query: str = "") -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            self.base + "purchase-history" + query,
            secure=True,
            headers={"Authorization": "Bearer " + token},
        )

    def test_history_authorization_and_reversal_state(self) -> None:
        path = self.base + "purchase-history"
        self.assertEqual(self.client.get(path, secure=True).status_code, 401)
        self.assertEqual(
            self.post("purchases", self.purchase, self.token).status_code, 201
        )
        for token, status in ((self.bearer, 403), (self.outside, 404)):
            denied = self.history(token)
            self.assertEqual((denied.status_code, denied.content), (status, b""))
        for query in ("?q=x", "?cursor=", "?cursor=invalid", "?cursor=x&cursor=y"):
            self.assertEqual(self.history(self.token, query).status_code, 400)
        reply = self.history(self.token)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        entry = reply.json()["purchases"][0]
        self.assertTrue(entry["created_at"].endswith("Z"))
        expected = {
            "id": self.purchase["request_id"],
            "created_at": entry["created_at"],
            "supplier": None,
            "total_cents": "121",
            "lines": [{**self.line, "name_en": "Tea", "name_sw": "Chai"}],
            "assignment_id": None,
            "receipt_id": None,
            "reversed": False,
        }
        self.assertEqual(reply.json(), {"purchases": [expected], "next": None})
        for route, data, token, change in (
            (
                "delivery-assignments",
                self.assign,
                self.token,
                {"assignment_id": self.assign["request_id"]},
            ),
            (
                "receipts-of-stock",
                self.confirm,
                self.bearer,
                {"receipt_id": self.confirm["request_id"]},
            ),
            ("receipt-reversals", self.reverse, self.token, {"reversed": True}),
        ):
            self.assertEqual(self.post(route, data, token).status_code, 201)
            expected.update(change)
            self.assertEqual(self.history(self.token).json()["purchases"], [expected])
        revoke_access(self.token)
        self.assertEqual(self.history(self.token).status_code, 401)

    def test_history_pages_keep_their_place_after_new_orders(self) -> None:
        supplier = {"request_id": fresh(), "name": "Tea farm"}
        self.assertEqual(self.post("suppliers", supplier, self.token).status_code, 201)
        keys = [fresh() for _ in range(6)]
        for key in keys:
            data = {
                **self.purchase,
                "request_id": key,
                "supplier_id": supplier["request_id"],
            }
            self.assertEqual(self.post("purchases", data, self.token).status_code, 201)
        response = self.history(self.token)
        self.assertEqual(response.status_code, 200)
        page = response.json()
        self.assertEqual([row["id"] for row in page["purchases"]], keys[:0:-1])
        self.assertEqual(page["purchases"][0]["supplier"], "Tea farm")
        self.assertEqual(
            self.post("purchases", self.purchase, self.token).status_code, 201
        )
        cursor = page["next"]
        last = self.history(self.token, "?cursor=" + cursor).json()
        self.assertIsNone(last["next"])
        self.assertEqual([row["id"] for row in last["purchases"]], keys[:1])
        self.assertEqual(
            self.history(self.token, "?cursor=" + cursor + "x").status_code, 400
        )
        self.base = f"/shops/{create_shop(self.owner, uuid4(), 'Elsewhere')}/"
        self.assertEqual(self.history(self.token, "?cursor=" + cursor).status_code, 400)
        self.assertEqual(self.history(self.token).json()["purchases"], [])
