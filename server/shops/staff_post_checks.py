"""Check actual owner, attendant and cross-shop writes through Django."""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens
from accounts.models import User

from .creation import create_shop
from .scope import my_shops

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

phones = count(20000000)


@override_settings(ALLOWED_HOSTS=["testserver"])
class StaffWriteTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.owner = User.objects.create_user("07" + str(next(phones)))
        self.staff = User.objects.create_user("07" + str(next(phones)))
        self.boss = issue_tokens(self.owner).access
        self.worker = issue_tokens(self.staff).access
        self.shop = create_shop(self.owner, uuid4(), "Shop")
        self.path = f"/shops/{self.shop}/memberships"
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.grant = {
            "request_id": str(uuid4()),
            "user_id": str(self.staff.pk),
            "operation": "grant",
        }

    def send(self, data: object, access: str) -> _MonkeyPatchedWSGIResponse:
        return self.client.post(
            self.path,
            data,
            content_type="application/json",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + access,
            HTTP_ORIGIN="https://testserver",
            HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
        )

    def test_history_and_access_after_retry_and_removal(self) -> None:
        self.assertEqual(self.send(self.grant, self.worker).status_code, 404)
        reply = self.send(self.grant, self.boss)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        member = reply.json()["id"]
        self.assertEqual(UUID(member).version, 4)
        self.assertEqual(self.send(self.grant, self.boss).json(), reply.json())
        self.assertEqual(self.send(self.grant, self.worker).status_code, 403)
        self.assertEqual(
            self.send({**self.grant, "operation": "revoke"}, self.boss).status_code, 409
        )
        self.assertEqual(
            self.send(
                {**self.grant, "operation": "revoke", "request_id": str(uuid4())},
                self.boss,
            ).json(),
            reply.json(),
        )
        self.assertEqual(self.send(self.grant, self.boss).json(), reply.json())
        self.assertEqual(self.send(self.grant, self.worker).status_code, 404)
        self.assertFalse(my_shops(self.staff))
        events = self.client.get(
            f"/shops/{self.shop}/audit",
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + self.boss,
        ).json()["events"]
        changes = [(e["reason"], e["subject_id"]) for e in events if "subject_id" in e]
        self.assertEqual(changes, [("REVOKED", member), ("GRANTED", member)])

    def test_reject_role_injection_and_unavailable_targets(self) -> None:
        for fields in (
            {"operation": "owner"},
            {"role": "owner"},
            {"shop_id": str(uuid4())},
            {"user_id": "xxx"},
            {"user_id": str(self.staff.pk).replace("-", "")},
            {"operation": True},
            {"request_id": "bad"},
        ):
            with self.subTest(fields=fields):
                self.assertEqual(
                    self.send({**self.grant, **fields}, self.boss).status_code, 400
                )
        self.assertEqual(
            self.send(
                {**self.grant, "user_id": str(self.owner.pk)}, self.boss
            ).status_code,
            403,
        )
        self.assertEqual(
            self.send({**self.grant, "user_id": str(uuid4())}, self.boss).status_code,
            404,
        )
        self.assertFalse(my_shops(self.staff))
