"""Exercise the product write API through browser and Android authentication."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF
from shops.scope import shop_scope

from .creation_checks import details
from .models import Product

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProductPostTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.path = f"/shops/{FIRST}/products"
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.data = details()
        self.owner = User.objects.get(pk=OWNER.pk)
        self.token = issue_tokens(self.owner).access

    def post(
        self,
        body: object,
        bearer: str = "",
        *,
        path: str = "",
        media: str = "application/json",
        origin: str = "https://testserver",
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": origin,
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        return self.client.post(
            path or self.path, body, secure=True, content_type=media, headers=headers
        )

    def test_browser_create_android_replay_and_conflict(self) -> None:
        provider = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=provider):
            self.assertEqual(
                self.post(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=provider.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post(proof, path="/auth/otp/verify").status_code, 204)
        self.data.update(barcode="001234", name_en="é" * 120, name_sw="é" * 120)
        reply = self.post(self.data)
        self.assertEqual(reply.status_code, 201)
        self.assertIn("no-store", reply["Cache-Control"])
        self.assertEqual(reply.json(), {"id": self.data["request_id"], "version": 1})
        found = self.client.get(
            self.path, {"barcode": self.data["barcode"]}, secure=True
        )
        self.assertEqual(found.status_code, 200)
        self.assertEqual(
            [p["id"] for p in found.json()["products"]], [self.data["request_id"]]
        )
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        repeat = self.post(self.data, self.token)
        self.assertEqual(repeat.status_code, 201)
        self.assertEqual(repeat.json(), reply.json())
        for change in ({"request_id": str(uuid4())}, {"sell_price_cents": "123"}):
            conflict = self.post({**self.data, **change}, self.token)
            self.assertEqual(conflict.status_code, 409)
            self.assertEqual(conflict.content, b"")
        history = self.client.get(
            f"/shops/{FIRST}/audit",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + self.token,
        )
        events = [
            event
            for event in history.json()["events"]
            if event.get("subject_id") == self.data["request_id"]
        ]
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["reason"], "CREATED")
        self.assertNotIn("barcode", events[0])

    def test_role_scope_and_revocation(self) -> None:
        for user, status in ((STAFF, 403), (OTHER, 404)):
            token = issue_tokens(User.objects.get(pk=user.pk)).access
            response = self.post(self.data, token)
            self.assertEqual(response.status_code, status)
            self.assertEqual(response.content, b"")
        self.assertTrue(revoke_access(self.token))
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        self.assertEqual(self.post(self.data).status_code, 401)
        self.assert_no_insert()

    def assert_no_insert(self) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            self.assertFalse(
                Product.objects.filter(pk=self.data["request_id"]).exists()
            )

    def test_reject_invalid_or_ambiguous_requests(self) -> None:
        duplicate = '{"name_sw":"injected",' + json.dumps(self.data)[1:]
        for body in (
            duplicate,
            b"\xff",
            "[]",
            {**self.data, "shop_id": str(FIRST)},
            {**self.data, "sell_price_cents": 1},
            {**self.data, "is_archived": "true"},
            {**self.data, "sell_price_cents": "0"},
            {**self.data, "reorder_thousandths": "2.2"},
        ):
            with self.subTest(body=body):
                self.assertEqual(self.post(body, self.token).status_code, 400)
        self.assertEqual(
            self.post(self.data, self.token, path=self.path + "?q=1").status_code, 400
        )
        self.assertEqual(
            self.post(self.data, self.token, origin="https://other.test").status_code,
            403,
        )
        self.assertEqual(
            self.post("{}", self.token, media="text/plain").status_code, 415
        )
        self.assertEqual(self.post(" " * 4097, self.token).status_code, 413)
        self.assert_no_insert()
