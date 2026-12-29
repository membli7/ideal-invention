"""Exercise supplier writes and bounded reads as the restricted database user."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD

from .suppliers import create_supplier

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class SupplierHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.path = f"/shops/{FIRST}/suppliers"
        self.owner = User.objects.get(pk=OWNER.pk)
        self.token = issue_tokens(self.owner).access
        self.staff = issue_tokens(User.objects.get(pk=STAFF.pk)).access
        self.data = {"request_id": str(uuid4()), "name": "Soko " + uuid4().hex}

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
            f"/shops/{shop}/suppliers",
            params,
            secure=True,
            HTTP_AUTHORIZATION="Bearer " + token,
        )

    def test_browser_creation_android_replay_and_staff_selection(self) -> None:
        sms = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            self.assertEqual(
                self.post(proof, path="/auth/otp/request").status_code, 202
            )
            proof.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            self.assertEqual(self.post(proof, path="/auth/otp/verify").status_code, 204)
        result = self.post(self.data)
        self.assertEqual(result.status_code, 201)
        self.assertIn("no-store", result["Cache-Control"])
        self.assertEqual(result.json(), {"id": self.data["request_id"]})
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        retry = self.post(self.data, self.token)
        self.assertEqual(retry.status_code, 201)
        self.assertEqual(retry.json(), result.json())
        self.assertEqual(
            self.post({**self.data, "name": "X"}, self.token).status_code, 409
        )
        create_supplier(OWNER, THIRD, uuid4(), self.data["name"])
        selection = self.get(self.staff, q=self.data["name"].lower())
        self.assertIn("no-store", selection["Cache-Control"])
        self.assertEqual(
            selection.json(),
            {"suppliers": [{**result.json(), "name": self.data["name"]}], "next": None},
        )

    def test_scope_revalidation(self) -> None:
        other = issue_tokens(User.objects.get(pk=OTHER.pk)).access
        self.assertEqual(self.get(other).status_code, 404)
        self.assertEqual(self.post(self.data, other).status_code, 404)
        self.assertEqual(self.post(self.data, self.staff).status_code, 403)
        self.assertTrue(revoke_access(self.token))
        self.assertEqual(self.get(self.token).status_code, 401)
        self.assertEqual(self.post(self.data, self.token).status_code, 401)
        self.assertEqual(
            self.get(self.staff, q=self.data["name"]).json()["suppliers"], []
        )

    def test_paging_with_repeated_names_is_bound_to_shop_actor_and_filter(self) -> None:
        term = self.data["name"]
        ids = sorted(
            str(create_supplier(OWNER, FIRST, uuid4(), term)) for _ in range(51)
        )
        page = self.get(self.token, q=term).json()
        cursor = page["next"]
        self.assertTrue(cursor)
        self.assertEqual([s["id"] for s in page["suppliers"]], ids[:50])
        last = self.get(self.token, q=term, cursor=cursor).json()
        self.assertEqual(
            last, {"suppliers": [{"name": term, "id": ids[-1]}], "next": None}
        )
        for token, shop, q, key in (
            (self.staff, FIRST, term, cursor),
            (self.token, THIRD, term, cursor),
            (self.token, FIRST, "x", cursor),
            (self.token, FIRST, term, cursor + "x"),
        ):
            self.assertEqual(self.get(token, shop, q=q, cursor=key).status_code, 400)

    def test_reject_ambiguous_and_invalid_inputs(self) -> None:
        for body in (
            '{"name":"x",' + json.dumps(self.data)[1:],
            {**self.data, "name": 12},
            {**self.data, "shop_id": str(THIRD)},
            {**self.data, "name": " "},
            {**self.data, "request_id": "x"},
        ):
            self.assertEqual(self.post(body, self.token).status_code, 400)
        self.assertEqual(self.post("x" * 2049, self.token).status_code, 413)
        for query in (
            "q=a&q=b",
            "q=",
            "q=%0A",
            "q=" + "x" * 121,
            "cursor=",
            "cursor=%C3%A9",
            "cost=1",
        ):
            self.assertEqual(
                self.client.get(
                    self.path + "?" + query,
                    secure=True,
                    HTTP_AUTHORIZATION="Bearer " + self.token,
                ).status_code,
                400,
            )
        self.assertEqual(self.get(self.token).status_code, 200)
