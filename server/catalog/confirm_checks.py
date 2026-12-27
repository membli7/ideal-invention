"""Check import confirmation with the real, restricted database login."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens
from accounts.models import User
from audit.models import AuditEvent
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF
from shops.scope import shop_scope

from .creation import create_product
from .creation_checks import details
from .models import Product
from .preview_checks import HEADER

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class ConfirmTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.path = f"/shops/{FIRST}/products/import/confirm"
        self.owner = issue_tokens(User.objects.get(pk=OWNER.pk)).access
        self.codes = [uuid4().hex, uuid4().hex]
        self.csv = HEADER.decode() + "".join(
            f"Tea,Chai,kg,{code},0.01,0.123\n" for code in self.codes
        )
        self.keys = sorted([str(uuid4()), str(uuid4())])
        self.payload = {"csv": self.csv, "request_ids": self.keys}

    def send(
        self,
        body: object,
        token: str | None = None,
        media: str = "application/json",
        suffix: str = "",
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if token is None:
            token = self.owner
        if token:
            headers["Authorization"] = "Bearer " + token
        return self.client.post(
            self.path + suffix, body, secure=True, content_type=media, headers=headers
        )

    def counts(self, expected: int) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(
                Product.objects.filter(shop_id=FIRST, pk__in=self.keys).count(),
                expected,
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST, subject_id__in=self.keys
                ).count(),
                expected,
            )

    def test_only_owner_confirm_once(self) -> None:
        for who, status in ((OTHER, 404), (STAFF, 403)):
            token = issue_tokens(User.objects.get(pk=who.pk)).access
            self.assertEqual(self.send(self.payload, token).status_code, status)
        self.assertEqual(self.send(self.payload, "").status_code, 401)
        self.counts(0)
        for _ in range(2):
            response = self.send(self.payload)
            self.assertEqual(response.status_code, 201)
            self.assertIn("no-store", response["Cache-Control"])
            self.assertEqual(response.json(), {"ids": self.keys})
            self.counts(2)
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            row = Product.objects.get(shop_id=FIRST, pk=UUID(self.keys[0]))
            self.assertEqual(row.sell_price_cents, 1)
            self.assertEqual(str(row.reorder_level), "0.123")
        self.assertEqual(
            self.send(
                {**self.payload, "csv": self.csv.replace("Tea", "New")}
            ).status_code,
            409,
        )
        self.counts(2)

    def test_conflict_on_last_row_rolls_back_products_and_events(self) -> None:
        create_product(OWNER, FIRST, {**details(), "barcode": self.codes[-1]})
        response = self.send(self.payload)
        self.assertEqual(response.status_code, 409)
        self.assertFalse(response.content)
        self.counts(0)

    def test_invalid_batch_has_no_effect(self) -> None:
        for body in (
            {},
            {**self.payload, "extra": "data"},
            {**self.payload, "request_ids": self.keys[:1]},
            {**self.payload, "request_ids": [self.keys[0]] * 2},
            {**self.payload, "request_ids": [self.keys[0], 1]},
            {**self.payload, "request_ids": [self.keys[0], "bad"]},
            {**self.payload, "csv": self.csv.replace("0.01", "1.001")},
            {**self.payload, "csv": self.csv.replace(self.codes[1], self.codes[0])},
            '{"csv":"bad",' + json.dumps(self.payload)[1:],
        ):
            self.assertEqual(self.send(body).status_code, 400)
        self.assertEqual(self.send(self.payload, suffix="?extra=1").status_code, 400)
        self.assertEqual(self.send(b"x", media="text/plain").status_code, 415)
        self.assertEqual(self.send(b"x" * 524289).status_code, 413)
        self.counts(0)
