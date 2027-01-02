"""End-to-end authorization and wire format for sales."""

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
from customers.credit import create_customer
from customers.models import DebtEntry
from ledger.models import JournalRecord
from purchases.models import StockMovement
from shops.changes import change_staff
from shops.creation import create_shop
from shops.permissions import Action
from shops.scope import shop_scope

from .models import AmountSaleRecord, ItemReturn, Sale, SaleLine

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

numbers = count()


@override_settings(ALLOWED_HOSTS=["testserver"])
class SaleHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.owner, self.staff, other = [
            User.objects.create_user("0763" + str(next(numbers)).zfill(6))
            for _ in range(3)
        ]
        self.token, self.attendant, self.outside = [
            issue_tokens(user).access for user in (self.owner, self.staff, other)
        ]
        self.shop = create_shop(self.owner, uuid4(), "Store")
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.path = f"/shops/{self.shop}/sales/amount"
        self.data = {
            "request_id": str(uuid4()),
            "amount_cents": "9223372036854775807",
            "cash_cents": "1",
            "mpesa_cents": "9223372036854775806",
        }

    def post(
        self,
        body: object,
        token: str | None = None,
        *,
        path: str = "",
        content_type: str = "application/json",
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        return self.client.post(
            path or self.path,
            body,
            content_type=content_type,
            secure=True,
            headers=headers,
        )

    def test_attendant_exact_retry_and_conflicts(self) -> None:
        for _ in range(2):
            reply = self.post(self.data, self.attendant)
            self.assertEqual(reply.status_code, 201)
            self.assertEqual(reply.json(), {"id": self.data["request_id"]})
            self.assertIn("no-store", reply["Cache-Control"])
        altered = {
            **self.data,
            "cash_cents": "0",
            "mpesa_cents": self.data["amount_cents"],
        }
        for body, token in ((self.data, self.token), (altered, self.attendant)):
            reply = self.post(body, token)
            self.assertEqual((reply.status_code, reply.content), (409, b""))
        with shop_scope(self.owner, self.shop, Action.RECORD_SALE):
            self.assertEqual(
                AmountSaleRecord.objects.filter(shop_id=self.shop).count(), 1
            )

    def test_browser_owner_and_mixed_credentials(self) -> None:
        sms = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(
                self.post(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post(proof, path="/auth/otp/verify").status_code, 204)
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        self.assertEqual(self.post(self.data).status_code, 201)

    def test_revoked_access_and_outsider(self) -> None:
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        revoke_access(self.token)
        for token, status in (
            (self.outside, 404),
            (self.attendant, 404),
            (self.token, 401),
            ("", 401),
        ):
            reply = self.post(self.data, token)
            self.assertEqual((reply.status_code, reply.content), (status, b""))
        self.assert_empty()

    def assert_empty(self) -> None:
        with shop_scope(self.owner, self.shop, Action.RECORD_SALE):
            self.assertFalse(
                AmountSaleRecord.objects.filter(shop_id=self.shop).exists()
            )

    def test_owner_credit_retry_and_customer_scope(self) -> None:
        local = create_customer(self.owner, self.shop, uuid4(), "Private")
        second = create_shop(self.owner, uuid4(), "Other")
        foreign = create_customer(self.owner, second, uuid4(), "Private")
        data = {
            **self.data,
            "mpesa_cents": "1",
            "credit_cents": "9223372036854775805",
            "customer_id": str(local),
        }
        for token, customer, expected in (
            (None, local, 401),
            (self.attendant, local, 403),
            (self.attendant, foreign, 403),
            (self.outside, local, 404),
            (self.token, foreign, 404),
            (self.token, uuid4(), 404),
        ):
            denied = self.post({**data, "customer_id": str(customer)}, token)
            self.assertEqual((denied.status_code, denied.content), (expected, b""))
        self.assert_empty()
        for _ in range(2):
            result = self.post(data, self.token)
            self.assertEqual(result.status_code, 201)
            self.assertEqual(result.json(), {"id": data["request_id"]})
        self.assertEqual(self.post(self.data, self.token).status_code, 409)
        with shop_scope(self.owner, self.shop, Action.MANAGE_CREDIT):
            debt = DebtEntry.objects.get(shop_id=self.shop)
            self.assertEqual((debt.customer_id, debt.cents), (local, 2**63 - 3))
        receipt = self.client.get(
            f"/shops/{self.shop}/sales/receipts/{data['request_id']}",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + self.token,
        )
        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.json()["credit_cents"], data["credit_cents"])
        self.assertEqual(receipt.json()["total_cents"], data["amount_cents"])
        self.assertNotIn(str(local).encode(), receipt.content)
        self.assertNotIn(b"Private", receipt.content)

    def test_credit_input_must_be_explicit_and_complete(self) -> None:
        customer = create_customer(self.owner, self.shop, uuid4(), "Buyer")
        unpaid = {**self.data, "amount_cents": "2", "mpesa_cents": "0"}
        valid = {**unpaid, "credit_cents": "1", "customer_id": str(customer)}
        for bad in (
            unpaid,
            {**unpaid, "customer_id": str(customer)},
            {**unpaid, "credit_cents": "1"},
            {**valid, "credit_cents": "0", "amount_cents": "1"},
            {**valid, "credit_cents": "2"},
            {**valid, "credit_cents": 1},
            {**valid, "credit_cents": "01"},
            {**valid, "customer_id": "bad"},
            {**valid, "label": "Buyer"},
            {**valid, "account_id": str(uuid4())},
            json.dumps(valid)[:-1] + ',"credit_cents":"1"}',
        ):
            denied = self.post(bad, self.token)
            self.assertEqual((denied.status_code, denied.content), (400, b""))
        self.assert_empty()
        sms = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(
                self.post(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post(proof, path="/auth/otp/verify").status_code, 204)
        credit_only = {**valid, "cash_cents": "0", "credit_cents": "2"}
        self.assertEqual(
            self.client.post(
                self.path, credit_only, content_type="application/json", secure=True
            ).status_code,
            403,
        )
        self.assertEqual(self.post(credit_only, self.token).status_code, 401)
        self.assertEqual(self.post(credit_only).status_code, 201)

    def test_only_canonical_amount_and_tender(self) -> None:
        valid = {
            "request_id": self.data["request_id"],
            "amount_cents": "1",
            "cash_cents": "1",
            "mpesa_cents": "0",
        }
        for name in (
            "account_id",
            "shop_id",
            "discount_cents",
            "cost_cents",
            "actor_id",
            "credit_cents",
            "verified",
        ):
            self.assertEqual(
                self.post({**valid, name: "1"}, self.attendant).status_code, 400
            )
        for bad in (
            True,
            1,
            "01",
            "+1",
            "1\n",
            "١",
            "0.01",
            "-1",
            "",
            "9223372036854775808",
        ):
            self.assertEqual(
                self.post(
                    {**valid, "amount_cents": bad, "cash_cents": bad}, self.token
                ).status_code,
                400,
            )
        for body in (
            {**valid, "request_id": "bad"},
            {**valid, "mpesa_cents": "1"},
            {**valid, "amount_cents": "0", "cash_cents": "0"},
            json.dumps(valid)[:-1] + ',"cash_cents":"1"}',
            {},
        ):
            self.assertEqual(self.post(body, self.token).status_code, 400)
        self.assertEqual(
            self.post(valid, self.token, path=self.path + "?extra=x").status_code, 400
        )
        self.assertEqual(self.post("x" * 2049, self.token).status_code, 413)
        self.assertEqual(
            self.post("{}", self.token, content_type="text/plain").status_code, 415
        )
        self.assert_empty()

    def test_items_checked_prices_discounts_and_replay(self) -> None:
        self.path = f"/shops/{self.shop}/sales/items"
        product = create_product(self.owner, self.shop, details())
        row = {
            "product_id": str(product),
            "unit": "kg",
            "quantity_thousandths": "500",
            "discount_cents": "0",
        }
        body = {
            "request_id": str(uuid4()),
            "lines": [row],
            "cash_cents": "1000",
            "mpesa_cents": "275",
        }
        discount = {
            **body,
            "request_id": str(uuid4()),
            "lines": [{**row, "discount_cents": "1"}],
            "mpesa_cents": "274",
        }
        self.assertEqual(self.post(discount, self.attendant).status_code, 403)
        for data, token in ((body, self.attendant), (discount, self.token)):
            for _ in range(2):
                reply = self.post(data, token)
                self.assertEqual(reply.status_code, 201)
                self.assertEqual(reply.json(), {"id": data["request_id"]})
                self.assertIn("no-store", reply["Cache-Control"])
            self.assertEqual(
                self.post({**data, "cash_cents": "999"}, token).status_code, 409
            )
        self.assertEqual(self.post(body, self.outside).status_code, 404)
        revoke_access(self.attendant)
        self.assertEqual(self.post(body, self.attendant).status_code, 401)

    def item_credit_body(self) -> dict[str, object]:
        self.path = f"/shops/{self.shop}/sales/items"
        product = create_product(self.owner, self.shop, details())
        customer = create_customer(self.owner, self.shop, uuid4(), "Private")
        return {
            "request_id": str(uuid4()),
            "lines": [
                {
                    "product_id": str(product),
                    "unit": "kg",
                    "quantity_thousandths": "1000",
                    "discount_cents": "0",
                }
            ],
            "cash_cents": "1275",
            "mpesa_cents": "125",
            "credit_cents": "1150",
            "customer_id": str(customer),
        }

    def test_item_credit_scope_and_strict_tender(self) -> None:
        body = self.item_credit_body()
        second = create_shop(self.owner, uuid4(), "Other")
        foreign = create_customer(self.owner, second, uuid4(), "Private")
        for token, customer, expected in (
            (None, body["customer_id"], 401),
            (self.attendant, body["customer_id"], 403),
            (self.attendant, str(foreign), 403),
            (self.outside, body["customer_id"], 404),
            (self.token, str(foreign), 404),
            (self.token, str(uuid4()), 404),
        ):
            denied = self.post({**body, "customer_id": customer}, token)
            self.assertEqual((denied.status_code, denied.content), (expected, b""))
        for field in ("customer_id", "credit_cents"):
            missing = {k: v for k, v in body.items() if k != field}
            self.assertEqual(self.post(missing, self.token).status_code, 400)
        for change in (
            {"customer_id": None},
            {"customer_id": "bad"},
            {"credit_cents": "0", "mpesa_cents": "1275"},
            {"credit_cents": "01150"},
            {"credit_cents": "1151"},
            {"credit_cents": "1149"},
            {"credit_cents": 1150},
            {"credit_cents": True},
            {"amount_cents": "2550"},
        ):
            with self.subTest(change=change):
                self.assertEqual(
                    self.post({**body, **change}, self.token).status_code, 400
                )
        with shop_scope(self.owner, self.shop, Action.MANAGE_CREDIT):
            self.assertFalse(Sale.objects.filter(shop_id=self.shop).exists())
            self.assertFalse(DebtEntry.objects.filter(shop_id=self.shop).exists())
        full = {**body, "cash_cents": "0", "mpesa_cents": "0", "credit_cents": "2550"}
        self.assertEqual(self.post(full, self.token).status_code, 201)

    def test_item_credit_replay_receipt_and_refund_guard(self) -> None:
        body = self.item_credit_body()
        sale = body["request_id"]
        for _ in range(2):
            response = self.post(body, self.token)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json(), {"id": sale})
            self.assertIn("no-store", response["Cache-Control"])
        alternate = create_customer(self.owner, self.shop, uuid4(), "Private")
        for change in (
            {"customer_id": str(alternate)},
            {"cash_cents": "1276", "credit_cents": "1149"},
        ):
            self.assertEqual(self.post({**body, **change}, self.token).status_code, 409)
        root = f"/shops/{self.shop}/sales/"
        receipt = self.client.get(
            root + f"receipts/{sale}",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + self.token,
        )
        self.assertEqual(receipt.status_code, 200)
        self.assertEqual(receipt.json()["kind"], "item_credit")
        self.assertEqual(receipt.json()["credit_cents"], "1150")
        self.assertNotIn(str(body["customer_id"]).encode(), receipt.content)
        self.assertNotIn(b"Private", receipt.content)
        refund = {
            "request_id": str(uuid4()),
            "sale_id": sale,
            "product_id": receipt.json()["lines"][0]["product_id"],
            "quantity_thousandths": "500",
            "cash_cents": "1275",
            "mpesa_cents": "0",
            "disposition": "resalable",
        }
        denied = self.post(refund, self.token, path=root + "returns")
        self.assertEqual((denied.status_code, denied.content), (409, b""))
        with shop_scope(self.owner, self.shop, Action.MANAGE_CREDIT):
            debt = DebtEntry.objects.get(shop_id=self.shop)
            self.assertEqual(str(debt.customer_id), body["customer_id"])
            self.assertEqual(debt.cents, 1150)
            self.assertEqual(Sale.objects.filter(shop_id=self.shop).count(), 1)
            self.assertEqual(JournalRecord.objects.filter(shop_id=self.shop).count(), 1)
            self.assertEqual(StockMovement.objects.filter(shop_id=self.shop).count(), 1)

    def test_credit_returns_require_exact_debt_and_protect_retries(self) -> None:
        body = self.item_credit_body()
        self.assertEqual(self.post(body, self.token).status_code, 201)
        self.path = f"/shops/{self.shop}/sales/returns"
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            product = SaleLine.objects.get(shop_id=self.shop).product_id
        first = {
            "request_id": str(uuid4()),
            "sale_id": body["request_id"],
            "product_id": str(product),
            "quantity_thousandths": "500",
            "cash_cents": "0",
            "mpesa_cents": "125",
            "debt_reduction_cents": "1150",
            "disposition": "resalable",
        }
        for token, status in ((None, 401), (self.attendant, 403), (self.outside, 404)):
            denied = self.post(first, token)
            self.assertEqual((denied.status_code, denied.content), (status, b""))
        other = create_shop(self.owner, uuid4(), "Other")
        hidden = self.post(first, self.token, path=f"/shops/{other}/sales/returns")
        self.assertEqual((hidden.status_code, hidden.content), (404, b""))
        for invalid in (None, True, 1150, "01150", "-1", "1151", "9223372036854775808"):
            with self.subTest(invalid=invalid):
                denied = self.post(
                    {**first, "debt_reduction_cents": invalid}, self.token
                )
                self.assertEqual((denied.status_code, denied.content), (400, b""))
        for change in (
            {"customer_id": body["customer_id"]},
            {"debt_id": body["request_id"]},
            {"debt_reduction_cents": "1149", "cash_cents": "1"},
            {"mpesa_cents": "124"},
        ):
            self.assertEqual(
                self.post({**first, **change}, self.token).status_code, 400
            )
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertFalse(ItemReturn.objects.filter(shop_id=self.shop).exists())
        final = {
            **first,
            "request_id": str(uuid4()),
            "disposition": "discarded",
            "cash_cents": "1275",
            "mpesa_cents": "0",
            "debt_reduction_cents": "0",
        }
        for part in (first, final, first, final):
            response = self.post(part, self.token)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json(), {"id": part["request_id"]})
            self.assertIn("no-store", response["Cache-Control"])
            omitted = {k: v for k, v in part.items() if k != "debt_reduction_cents"}
            self.assertEqual(self.post(omitted, self.token).status_code, 409)
        changed = {**first, "debt_reduction_cents": "0"}
        self.assertEqual(self.post(changed, self.token).status_code, 409)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            debt = DebtEntry.objects.get(shop_id=self.shop)
            self.assertEqual(debt.cents, 1150)
            self.assertCountEqual(
                ItemReturn.objects.filter(shop_id=self.shop).values_list(
                    "debt_id", "debt_cents"
                ),
                [(debt.pk, 1150), (debt.pk, 0)],
            )
            self.assertEqual(
                JournalRecord.objects.filter(shop_id=self.shop, event="return").count(),
                2,
            )
            self.assertEqual(StockMovement.objects.filter(shop_id=self.shop).count(), 2)

    def test_credit_return_preview_is_private_current_and_read_only(self) -> None:
        body = self.item_credit_body()
        sale = body["request_id"]
        self.assertEqual(self.post(body, self.token).status_code, 201)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            product = str(SaleLine.objects.get(shop_id=self.shop).product_id)
        path = f"/shops/{self.shop}/sales/receipts/{sale}/return-preview/{product}"
        query = "?quantity_thousandths=500"

        def preview(
            token: str | None, url: str = path + query
        ) -> _MonkeyPatchedWSGIResponse:
            headers = {"Authorization": "Bearer " + token} if token else {}
            return self.client.get(url, secure=True, headers=headers)

        for token, status in ((None, 401), (self.attendant, 403), (self.outside, 404)):
            denied = preview(token)
            self.assertEqual((denied.status_code, denied.content), (status, b""))
        other = create_shop(self.owner, uuid4(), "Other")
        for url in (
            path.replace(str(self.shop), str(other)),
            path.replace(product, str(uuid4())),
            path.replace(str(sale), str(uuid4())),
        ):
            self.assertEqual(preview(self.token, url + query).status_code, 404)
        for invalid in (
            "",
            query + "&quantity_thousandths=500",
            query + "&extra=1",
            "?quantity_thousandths=0",
            "?quantity_thousandths=01",
            "?quantity_thousandths=1001",
            "?quantity_thousandths=-1",
        ):
            self.assertEqual(preview(self.token, path + invalid).status_code, 400)
        expected = {
            "sale_id": sale,
            "product_id": product,
            "quantity_thousandths": "500",
            "debt_reduction_cents": "1150",
            "refund_cents": "125",
            "cash_limit_cents": "125",
            "mpesa_limit_cents": "125",
        }
        for _ in range(2):
            response = preview(self.token)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response.json(), expected)
        with shop_scope(self.owner, self.shop, Action.MANAGE_LEDGER):
            self.assertFalse(ItemReturn.objects.filter(shop_id=self.shop).exists())
            self.assertEqual(JournalRecord.objects.filter(shop_id=self.shop).count(), 1)
            self.assertEqual(StockMovement.objects.filter(shop_id=self.shop).count(), 1)
        refund = {
            "request_id": str(uuid4()),
            "sale_id": sale,
            "product_id": product,
            "quantity_thousandths": "500",
            "cash_cents": "0",
            "mpesa_cents": "125",
            "debt_reduction_cents": "1150",
            "disposition": "discarded",
        }
        returns = f"/shops/{self.shop}/sales/returns"
        self.assertEqual(self.post(refund, self.token, path=returns).status_code, 201)
        self.assertEqual(
            preview(self.token).json(),
            {
                **expected,
                "debt_reduction_cents": "0",
                "refund_cents": "1275",
                "cash_limit_cents": "1275",
                "mpesa_limit_cents": "0",
            },
        )
        stale = {**refund, "request_id": str(uuid4())}
        self.assertEqual(self.post(stale, self.token, path=returns).status_code, 400)
        self.assertEqual(
            preview(self.token, path + "?quantity_thousandths=501").status_code, 400
        )
        revoke_access(self.token)
        self.assertEqual(preview(self.token).status_code, 401)

    def test_reject_item_injection_and_ambiguous_json(self) -> None:
        self.path = f"/shops/{self.shop}/sales/items"
        product = create_product(self.owner, self.shop, details())
        row = {
            "product_id": str(product),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "discount_cents": "0",
        }
        body = {
            "request_id": str(uuid4()),
            "lines": [row],
            "cash_cents": "2550",
            "mpesa_cents": "0",
        }
        for bad in (
            {**body, "cash_cents": "1"},
            {**body, "mpesa_cents": False},
            {**body, "account_id": str(uuid4())},
            {**body, "lines": [row, row], "cash_cents": "5100"},
            {**body, "lines": [{**row, "cost_cents": "0"}]},
            {**body, "lines": [{**row, "sell_price_cents": "1"}]},
            json.dumps(body).replace('"unit":', '"unit":"kg","unit":'),
            {**body, "lines": [{**row, "quantity_thousandths": 1000}]},
            {**body, "cash_cents": "02550"},
            {**body, "cash_cents": None},
            {**body, "lines": "wrong"},
        ):
            self.assertEqual(self.post(bad, self.attendant).status_code, 400)
        self.assertEqual(self.post("x" * 65537, self.token).status_code, 413)
        self.assertEqual(
            self.post(body, self.token, path=self.path + "?x=1").status_code, 400
        )
        self.assertEqual(
            self.post("{}", self.token, content_type="text/plain").status_code, 415
        )
        with shop_scope(self.owner, self.shop, Action.RECORD_SALE):
            self.assertFalse(Sale.objects.filter(shop_id=self.shop).exists())

    def test_read_receipt_visibility_invalid_input_and_revocation(self) -> None:
        self.assertEqual(self.post(self.data, self.token).status_code, 201)
        root = f"/shops/{self.shop}/sales/receipts/"
        url = root + self.data["request_id"]

        def get(path: str, token: str, body: bytes = b"") -> _MonkeyPatchedWSGIResponse:
            return self.client.generic(
                "GET",
                path,
                data=body,
                secure=True,
                HTTP_AUTHORIZATION="Bearer " + token,
            )

        reply = get(url, self.token)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        self.assertEqual(reply.json()["total_cents"], self.data["amount_cents"])
        self.assertEqual(reply.json()["lines"], [])
        for path, token, body, code in (
            (url, self.attendant, b"", 404),
            (url, self.outside, b"", 404),
            (root + str(uuid4()), self.token, b"", 404),
            (root + "00000000-0000-0000-0000-000000000000", self.token, b"", 400),
            (url + "?staff=all", self.token, b"", 400),
            (url, self.token, b"{}", 400),
        ):
            denied = get(path, token, body)
            self.assertEqual((denied.status_code, denied.content), (code, b""))
        key = str(uuid4())
        row = {
            "product_id": str(create_product(self.owner, self.shop, details())),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "discount_cents": "0",
        }
        data = {
            "request_id": key,
            "lines": [row],
            "cash_cents": "2550",
            "mpesa_cents": "0",
        }
        self.assertEqual(
            self.post(
                data, self.attendant, path=f"/shops/{self.shop}/sales/items"
            ).status_code,
            201,
        )
        own = get(root + key, self.attendant)
        self.assertEqual(own.status_code, 200)
        self.assertEqual(own.json(), get(root + key, self.token).json())
        self.assertEqual(
            own.json()["lines"],
            [
                {
                    **row,
                    "name_en": "Tea",
                    "name_sw": "Chai",
                    "unit_price_cents": "2550",
                    "revenue_cents": "2550",
                }
            ],
        )
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        self.assertEqual(get(root + key, self.attendant).status_code, 404)
        revoke_access(self.token)
        self.assertEqual(get(url, self.token).status_code, 401)

    def test_owner_partial_returns_from_an_attendant_receipt(self) -> None:
        root = f"/shops/{self.shop}/sales/"
        product = str(create_product(self.owner, self.shop, details()))
        sale = str(uuid4())
        row = {
            "product_id": product,
            "unit": "kg",
            "quantity_thousandths": "1000",
            "discount_cents": "0",
        }
        receipt = {
            "request_id": sale,
            "lines": [row],
            "cash_cents": "1550",
            "mpesa_cents": "1000",
        }
        self.assertEqual(
            self.post(receipt, self.attendant, path=root + "items").status_code, 201
        )
        self.path = root + "returns"
        payload = {
            "request_id": str(uuid4()),
            "sale_id": sale,
            "product_id": product,
            "quantity_thousandths": "500",
            "cash_cents": "275",
            "mpesa_cents": "1000",
            "disposition": "resalable",
        }
        for token, status in ((None, 401), (self.attendant, 403), (self.outside, 404)):
            denied = self.post(payload, token)
            self.assertEqual((denied.status_code, denied.content), (status, b""))
        for field in ("sale_id", "product_id"):
            hidden = self.post({**payload, field: str(uuid4())}, self.token)
            self.assertEqual((hidden.status_code, hidden.content), (404, b""))
        invalid: tuple[dict[str, object], ...] = (
            {"quantity_thousandths": "0500"},
            {"quantity_thousandths": 500},
            {"quantity_thousandths": "0"},
            {"quantity_thousandths": "1001"},
            {"cash_cents": "276"},
            {"cash_cents": True},
            {"sale_id": sale.upper() + " "},
            {"cost_cents": "0"},
            {"disposition": "sell"},
            {"disposition": []},
            {"disposition": True},
            {"line_id": str(uuid4())},
        )
        for changed in invalid:
            with self.subTest(changed=changed):
                self.assertEqual(
                    self.post({**payload, **changed}, self.token).status_code, 400
                )
        preview = self.client.get(
            root + f"receipts/{sale}/return-preview/{product}?quantity_thousandths=500",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + self.token,
        )
        self.assertEqual((preview.status_code, preview.content), (404, b""))
        wrong_shape = {**payload, "debt_reduction_cents": "0"}
        self.assertEqual(self.post(wrong_shape, self.token).status_code, 409)
        for _ in range(2):
            response = self.post(payload, self.token)
            self.assertEqual(response.status_code, 201)
            self.assertEqual(response.json(), {"id": payload["request_id"]})
            self.assertIn("no-store", response["Cache-Control"])
        changed_disposition = {**payload, "disposition": "discarded"}
        self.assertEqual(self.post(changed_disposition, self.token).status_code, 409)
        final = {
            **changed_disposition,
            "request_id": str(uuid4()),
            "cash_cents": "1275",
            "mpesa_cents": "0",
        }
        self.assertEqual(self.post(final, self.token).status_code, 201)
        self.assertEqual(
            self.post({**final, "request_id": str(uuid4())}, self.token).status_code,
            400,
        )
        revoke_access(self.token)
        self.assertEqual(self.post(payload, self.token).status_code, 401)
