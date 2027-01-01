"""Exercise customer writes and bounded reads as the restricted database user."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.creation import create_shop
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD

from .credit import create_customer

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class CustomerHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.path = f"/shops/{FIRST}/customers"
        self.owner = User.objects.get(pk=OWNER.pk)
        self.token = issue_tokens(self.owner).access
        self.staff = issue_tokens(User.objects.get(pk=STAFF.pk)).access
        self.data = {"request_id": str(uuid4()), "label": "Demo " + uuid4().hex}

    def post(
        self, data: object, token: str | None = None, path: str = ""
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        return self.client.post(
            path or self.path,
            data,
            secure=True,
            content_type="application/json",
            headers=headers,
        )

    def get(
        self, token: str, shop: UUID = FIRST, **params: str
    ) -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            f"/shops/{shop}/customers",
            params,
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + token,
        )

    def test_credit_customers_are_owner_only_and_creation_is_idempotent(self) -> None:
        outsider = issue_tokens(User.objects.get(pk=OTHER.pk)).access
        for token, status in ((self.staff, 403), (outsider, 404)):
            for denied in (self.get(token), self.post(self.data, token)):
                self.assertEqual((denied.status_code, denied.content), (status, b""))
        self.assertEqual(self.client.get(self.path, secure=True).status_code, 401)
        self.assertEqual(self.post(self.data).status_code, 401)
        sms = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(
                self.post(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post(proof, path="/auth/otp/verify").status_code, 204)
        self.assertEqual(
            self.client.post(
                self.path, self.data, secure=True, content_type="application/json"
            ).status_code,
            403,
        )
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        result = self.post(self.data)
        self.assertEqual(result.status_code, 201)
        self.assertEqual(result.json(), {"id": self.data["request_id"]})
        self.assertIn("no-store", result["Cache-Control"])
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.assertEqual(self.post(self.data, self.token).json(), result.json())
        self.assertEqual(
            self.post({**self.data, "label": "Edited"}, self.token).status_code, 409
        )
        self.assertEqual(
            self.post(self.data, self.token, f"/shops/{THIRD}/customers").status_code,
            409,
        )
        revoke_access(self.token)
        self.assertEqual(self.get(self.token).status_code, 401)
        self.assertEqual(self.post(self.data, self.token).status_code, 401)

    def test_bad_fields_parameters_and_wrong_media(self) -> None:
        for data in (
            {**self.data, "phone": "not collected"},
            {**self.data, "shop_id": str(THIRD)},
            {**self.data, "label": " x"},
            {**self.data, "label": "x" * 121},
            {**self.data, "label": "line\nbreak"},
            {**self.data, "label": 1},
            {**self.data, "request_id": str(UUID(int=1))},
            json.dumps(self.data)[:-1] + ',"label":"changed"}',
        ):
            self.assertEqual(self.post(data, self.token).status_code, 400)
        self.assertEqual(
            self.post({**self.data, "label": "x" * 2049}, self.token).status_code, 413
        )
        self.assertEqual(
            self.post(self.data, self.token, self.path + "?extra=x").status_code, 400
        )
        self.assertEqual(
            self.client.post(
                self.path,
                "{}",
                secure=True,
                content_type="text/plain",
                HTTP_ORIGIN="https://testserver",
                HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
                HTTP_AUTHORIZATION="Bearer " + self.token,
            ).status_code,
            415,
        )
        for query in (
            "?label=x",
            "?cursor=a&cursor=b",
            "?cursor=",
            "?cursor=" + "x" * 513,
        ):
            reply = self.client.get(
                self.path + query,
                secure=True,
                HTTP_AUTHORIZATION="Bearer " + self.token,
            )
            self.assertEqual((reply.status_code, reply.content), (400, b""))
        self.assertEqual(
            self.client.generic(
                "GET",
                self.path,
                data=b"x",
                secure=True,
                HTTP_AUTHORIZATION="Bearer " + self.token,
            ).status_code,
            400,
        )

    def test_bounded_choices_keep_duplicates_private_and_bind_cursor_to_shop(
        self,
    ) -> None:
        isolated = create_shop(self.owner, uuid4(), "Credit")
        keys = [
            create_customer(self.owner, isolated, uuid4(), "Same label")
            for _ in range(3)
        ]
        with patch("customers.credit.PAGE_SIZE", 2):
            response = self.get(self.token, isolated)
            self.assertEqual(response.status_code, 200)
            self.assertIn("no-store", response["Cache-Control"])
            page = response.json()
            cursor = page["next"]
            self.assertTrue(cursor)
            self.assertNotIn("Same label", cursor)
            self.assertEqual(set(page), {"customers", "next"})
            self.assertEqual(len(page["customers"]), 2)
            self.assertEqual(
                self.get(self.token, THIRD, cursor=cursor).status_code, 400
            )
            self.assertEqual(
                self.get(self.token, isolated, cursor=cursor + "x").status_code, 400
            )
            last = self.get(self.token, isolated, cursor=cursor).json()
            self.assertIsNone(last["next"])
            self.assertEqual(
                page["customers"] + last["customers"],
                [{"id": str(k), "label": "Same label"} for k in sorted(keys)],
            )
