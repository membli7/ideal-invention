"""Exercise opening balance routes through real credentials under shop_app."""

from __future__ import annotations

from itertools import count
from typing import TYPE_CHECKING
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from shops.changes import change_staff
from shops.creation import create_shop

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

numbers = count()


@override_settings(ALLOWED_HOSTS=["testserver"])
class OpeningHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        owner, staff, other = [
            User.objects.create_user("0751" + str(next(numbers)).zfill(6))
            for _ in range(3)
        ]
        self.owner, self.staff, self.other = [
            issue_tokens(user).access for user in (owner, staff, other)
        ]
        shop = create_shop(owner, uuid4(), "Store")
        change_staff(owner, shop, uuid4(), staff.pk, True)
        self.path = f"/shops/{shop}/opening-balances"
        self.undo = f"/shops/{shop}/opening-reversals"
        self.another = f"/shops/{create_shop(owner, uuid4(), 'Other')}/"
        self.opening = {
            "request_id": str(uuid4()),
            "kind": "bank",
            "cents": "-9223372036854775807",
            "after_reversal": "",
        }
        self.reverse = {
            "request_id": str(uuid4()),
            "opening_id": self.opening["request_id"],
        }

    def call(
        self, path: str, token: str, body: object = None
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Authorization": "Bearer " + token,
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if body is None:
            return self.client.get(path, secure=True, headers=headers)
        return self.client.post(
            path, body, content_type="application/json", secure=True, headers=headers
        )

    def test_current_heads_survive_retries_and_corrections(self) -> None:
        self.assertEqual(self.call(self.path, self.owner).json(), {"openings": []})
        correction = {
            **self.opening,
            "request_id": str(uuid4()),
            "cents": "1",
            "after_reversal": self.reverse["request_id"],
        }
        for url, data, amount in (
            (self.path, self.opening, self.opening["cents"]),
            (self.undo, self.reverse, None),
            (self.path, correction, "1"),
        ):
            for _ in range(2):
                reply = self.call(url, self.owner, data)
                self.assertEqual(reply.status_code, 201)
                self.assertEqual(reply.json(), {"id": data["request_id"]})
                self.assertIn("no-store", reply["Cache-Control"])
            current = self.call(self.path, self.owner)
            self.assertIn("no-store", current["Cache-Control"])
            self.assertEqual(
                current.json(),
                {
                    "openings": [
                        {
                            "id": data["request_id"],
                            "kind": "bank",
                            "cents": amount,
                            "reversed": amount is None,
                        }
                    ]
                },
            )
        for url, data in ((self.path, self.opening), (self.undo, self.reverse)):
            self.assertEqual(
                self.call(
                    url, self.owner, {**data, "request_id": str(uuid4())}
                ).status_code,
                409,
            )
        for kind in ("mpesa", "cash", "agent_float"):
            data = {
                **self.opening,
                "request_id": str(uuid4()),
                "kind": kind,
                "cents": "99",
            }
            self.assertEqual(self.call(self.path, self.owner, data).status_code, 201)
        rows = self.call(self.path, self.owner).json()["openings"]
        self.assertEqual(
            [(r["kind"], r["cents"]) for r in rows],
            [("agent_float", "99"), ("bank", "1"), ("cash", "99"), ("mpesa", "99")],
        )

    def test_scope_and_revocation(self) -> None:
        self.assertEqual(
            self.call(self.path, self.owner, self.opening).status_code, 201
        )
        self.assertEqual(
            self.call(self.another + "opening-balances", self.owner).json(),
            {"openings": []},
        )
        self.assertEqual(
            self.call(
                self.another + "opening-reversals", self.owner, self.reverse
            ).status_code,
            404,
        )
        revoke_access(self.owner)
        for url, body in (
            (self.path, None),
            (self.path, self.opening),
            (self.undo, self.reverse),
        ):
            for token, status in (
                (self.staff, 403),
                (self.other, 404),
                (self.owner, 401),
            ):
                with self.subTest(url=url, status=status):
                    response = self.call(url, token, body)
                    self.assertEqual(
                        (response.status_code, response.content), (status, b"")
                    )

    def test_strict_wire_format(self) -> None:
        for url, body in ((self.path, self.opening), (self.undo, self.reverse)):
            for bad in (
                {**body, "shop_id": str(uuid4())},
                {**body, "request_id": "abc"},
                '{"a":"b","a":"c"}',
            ):
                self.assertEqual(self.call(url, self.owner, bad).status_code, 400)
            self.assertEqual(self.call(url, self.owner, "x" * 2049).status_code, 413)
            self.assertEqual(
                self.call(url + "?extra=x", self.owner, body).status_code, 400
            )
        for value in (
            1,
            True,
            "0",
            "-0",
            "01",
            "١",
            "+1",
            "-01",
            "1.2",
            "1\n",
            "9223372036854775808",
        ):
            self.assertEqual(
                self.call(
                    self.path, self.owner, {**self.opening, "cents": value}
                ).status_code,
                400,
            )
        for update in ({"kind": "capital"}, {"kind": "bogus"}, {"after_reversal": "x"}):
            self.assertEqual(
                self.call(
                    self.path, self.owner, {**self.opening, **update}
                ).status_code,
                400,
            )
        self.assertEqual(
            self.call(
                self.undo, self.owner, {**self.reverse, "opening_id": uuid4().hex}
            ).status_code,
            400,
        )
        self.assertEqual(self.call(self.path + "?extra=1", self.owner).status_code, 400)
        self.assertEqual(self.call(self.path, self.owner).json(), {"openings": []})
