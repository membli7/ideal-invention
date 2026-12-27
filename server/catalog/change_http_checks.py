"""Exercise product changes under both credential types and CSRF checks."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import shop_scope

from .creation import create_product
from .creation_checks import details
from .models import Product

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class ProductChangeHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.owner = User.objects.get(pk=OWNER.pk)
        self.access = issue_tokens(self.owner).access
        self.product = create_product(OWNER, FIRST, details())
        self.path = f"/shops/{FIRST}/products/{self.product}"
        self.edit = {
            **details(),
            "version": "1",
            "unit": "pack",
            "sell_price_cents": "1200",
        }
        self.archive = {"version": "2", "request_id": str(uuid4())}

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
            path, body, content_type="application/json", headers=headers, secure=True
        )

    def test_native_change_browser_retry_and_archive(self) -> None:
        edited = self.post(self.path + "/edit", self.edit, self.access)
        self.assertEqual(edited.status_code, 200)
        self.assertEqual(edited.json(), {"id": str(self.product), "version": 2})
        self.assertIn("no-store", edited["Cache-Control"])
        provider = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=provider):
            self.assertEqual(self.post("/auth/otp/request", proof).status_code, 202)
            proof.update(code=provider.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post("/auth/otp/verify", proof).status_code, 204)
        self.assertEqual(
            self.post(self.path + "/edit", self.edit, self.access).status_code, 401
        )
        self.assertEqual(
            self.post(self.path + "/edit", self.edit).json(), edited.json()
        )
        stale = {**self.archive, "version": "1"}
        self.assertEqual(self.post(self.path + "/archive", stale).status_code, 409)
        for _ in range(2):
            reply = self.post(self.path + "/archive", self.archive)
            self.assertEqual(reply.status_code, 200)
            self.assertEqual(reply.json(), {"id": str(self.product), "version": 3})
        self.assertEqual(
            self.post(self.path + "/edit", self.edit).json(), edited.json()
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            row = Product.objects.get(pk=self.product)
            self.assertEqual(
                (row.unit, row.sell_price_cents, row.is_archived, row.version),
                ("pack", 1200, True, 3),
            )

    def test_both_actions_reject_unauthorized_or_invalid_changes(self) -> None:
        staff = issue_tokens(User.objects.get(pk=STAFF.pk)).access
        other = issue_tokens(User.objects.get(pk=OTHER.pk)).access
        expired = issue_tokens(self.owner).access
        self.assertTrue(revoke_access(expired))
        for action, body in (
            ("edit", self.edit),
            ("archive", {**self.archive, "version": "1"}),
        ):
            path = self.path + "/" + action
            for token, status in (
                ("", 401),
                (expired, 401),
                (staff, 403),
                (other, 404),
            ):
                with self.subTest(action=action, status=status):
                    reply = self.post(path, body, token)
                    self.assertEqual(reply.status_code, status)
                    self.assertEqual(reply.content, b"")
            self.assertEqual(
                self.post(
                    path.replace(str(FIRST), str(THIRD)), body, self.access
                ).status_code,
                404,
            )
            for change in (
                {"version": "0"},
                {"request_id": "bad"},
                {"is_archived": "true"},
                {"shop_id": str(FIRST)},
            ):
                self.assertEqual(
                    self.post(path, {**body, **change}, self.access).status_code, 400
                )
            self.assertEqual(self.post(path, " " * 4097, self.access).status_code, 413)
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            row = Product.objects.get(pk=self.product)
            self.assertEqual((row.version, row.is_archived), (1, False))
