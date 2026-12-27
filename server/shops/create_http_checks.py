"""Exercise creation through both credentials under the runtime role."""

from __future__ import annotations

from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from audit.models import AuditEvent

from .permissions import Action
from .scope import my_shops, shop_scope

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class ShopPostTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.data = {"name": "Duka la Amani", "request_id": str(uuid4())}

    def send(
        self, body: object, bearer: str = "", path: str = "/shops"
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if bearer:
            headers["Authorization"] = "Bearer " + bearer
        return self.client.post(
            path, body, content_type="application/json", secure=True, headers=headers
        )

    def test_session_creates_first_shop_and_android_replays_same_key(self) -> None:
        sms = MemorySmsProvider()
        phone = "07" + "0" * 7 + "9"
        proof = {"phone": phone, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(
                self.send(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.send(proof, path="/auth/otp/verify").status_code, 204)
        result = self.send(self.data)
        self.assertEqual(result.status_code, 201)
        self.assertIn("no-store", result["Cache-Control"])
        shop_id = UUID(result.json()["id"])
        self.assertEqual(shop_id.version, 4)
        self.assertEqual(result.json(), {"id": str(shop_id), "version": 1})
        user = User.objects.get_by_natural_key(phone)
        pair = issue_tokens(user)
        self.assertEqual(self.send(self.data, pair.access).status_code, 401)
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        replay = self.send(self.data, pair.access)
        self.assertEqual(replay.status_code, 201)
        self.assertEqual(replay.json(), result.json())
        self.assertEqual(
            self.send({**self.data, "name": "Changed"}, pair.access).status_code, 409
        )
        self.assertEqual(len(my_shops(user)), 1)
        with shop_scope(user, shop_id, Action.VIEW_AUDIT):
            self.assertEqual(AuditEvent.objects.count(), 1)

    def test_no_authority_from_bearer_or_payload(self) -> None:
        pair = issue_tokens(User.objects.get(pk=UUID(int=2)))
        self.assertEqual(self.send(self.data).status_code, 401)
        self.assertEqual(self.send(self.data, pair.refresh).status_code, 401)
        self.assertEqual(self.send(self.data, pair.access).status_code, 403)
        self.assertTrue(revoke_access(pair.access))
        self.assertEqual(self.send(self.data, pair.access).status_code, 401)

    def test_reject_injected_fields_and_bad_input_without_creating(self) -> None:
        owner = User.objects.get(pk=UUID(int=1))
        token = issue_tokens(owner).access
        before = my_shops(owner)
        for origin, media, expected in (
            ("https://other.test", "application/json", 403),
            ("https://testserver", "text/plain", 415),
        ):
            reply = self.client.post(
                "/shops",
                "{}",
                secure=True,
                content_type=media,
                HTTP_ORIGIN=origin,
                HTTP_AUTHORIZATION="Bearer " + token,
                HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
            )
            self.assertEqual(reply.status_code, expected)
        for field in ("role", "owner", "user_id", "shop_id", "id"):
            with self.subTest(field=field):
                self.assertEqual(
                    self.send(
                        {**self.data, field: str(UUID(int=6))}, token
                    ).status_code,
                    400,
                )
        for name in ("", " X", "X ", "X" * 121, "X\nY", "\u0000", "\ud800", None, 12):
            self.assertEqual(
                self.send({**self.data, "name": name}, token).status_code, 400
            )
        for bad in ("invalid", str(UUID(int=1)), "A" + self.data["request_id"][1:]):
            self.assertEqual(
                self.send({**self.data, "request_id": bad}, token).status_code, 400
            )
        self.assertEqual(
            self.send(self.data, token, path="/shops?user=x").status_code, 400
        )
        self.assertEqual(
            self.send(
                '{"name":"X","name":"Y","request_id":"'
                + self.data["request_id"]
                + '"}',
                token,
            ).status_code,
            400,
        )
        self.assertEqual(self.send("x" * 1025, token).status_code, 413)
        self.assertEqual(my_shops(owner), before)
