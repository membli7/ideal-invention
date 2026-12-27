"""Only the selected shop's owner may preview CSV uploads."""

from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings
from django.utils.timezone import now

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import shop_scope

from .creation import create_product
from .creation_checks import details
from .models import Product
from .runtime_checks import item

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

HEADER = b"name_en,name_sw,unit,barcode,sell_price_kes,reorder_level\n"
BODY = HEADER + b"Milk,Maziwa,L,00123,45.90,1.2\n"


@override_settings(ALLOWED_HOSTS=["testserver"])
class PreviewTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.owner = User.objects.get(pk=OWNER.pk)
        self.token = issue_tokens(self.owner).access
        self.path = f"/shops/{FIRST}/products/import/preview"

    def post(
        self,
        token: str,
        body: bytes = BODY,
        *,
        media: str = "text/csv",
        suffix: str = "",
    ) -> _MonkeyPatchedWSGIResponse:
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": self.client.cookies["csrftoken"].value,
        }
        if token:
            headers["Authorization"] = "Bearer " + token
        return self.client.post(
            self.path + suffix, body, secure=True, content_type=media, headers=headers
        )

    def test_owner_checks_only_selected_barcodes_and_writes_nothing(self) -> None:
        local, archived, foreign = (uuid4().hex for _ in range(3))
        create_product(OWNER, FIRST, {**details(), "barcode": local})
        create_product(OWNER, THIRD, {**details(), "barcode": foreign})
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            row = item()
            row.barcode = archived
            row.is_archived = True
            row.save(force_insert=True)
            before = Product.objects.filter(shop_id=FIRST).count()
        body = (
            HEADER
            + "".join(
                f"Milk,Maziwa,L,{code},45.90,1.2\n"
                for code in (local, archived, foreign)
            ).encode()
            + b"bad,columns\n"
        )
        reply = self.post(self.token, body)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        self.assertEqual(
            reply.json(),
            {
                "rows": [
                    {"line": 2, "error": "barcode_taken"},
                    {"line": 3, "error": "barcode_taken"},
                    {
                        "line": 4,
                        "fields": {
                            "name_en": "Milk",
                            "name_sw": "Maziwa",
                            "unit": "L",
                            "barcode": foreign,
                            "sell_price_cents": "4590",
                            "reorder_thousandths": "1200",
                        },
                    },
                    {"line": 5, "error": "columns"},
                ]
            },
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            self.assertEqual(Product.objects.filter(shop_id=FIRST).count(), before)

    def test_permission_csrf_and_invalid_files(self) -> None:
        for who, status in ((STAFF, 403), (OTHER, 404)):
            token = issue_tokens(User.objects.get(pk=who.pk)).access
            self.assertEqual(self.post(token).status_code, status)
        self.assertEqual(self.post("").status_code, 401)
        self.assertEqual(
            self.client.post(
                self.path,
                BODY,
                secure=True,
                content_type="text/csv",
                HTTP_AUTHORIZATION="Bearer " + self.token,
            ).status_code,
            403,
        )
        self.assertEqual(
            self.post(self.token, media="application/octet-stream").status_code, 415
        )
        self.assertEqual(
            self.post(self.token, media="text/csv; charset=latin-1").status_code, 415
        )
        self.assertEqual(self.post(self.token, suffix="?confirm=1").status_code, 400)
        for body, status in (
            (b"bad", 400),
            (b"x" * 131073, 413),
            (HEADER + b"bad\n" * 201, 413),
        ):
            response = self.post(self.token, body)
            self.assertEqual(response.status_code, status)
            self.assertFalse(response.content)
        self.assertTrue(revoke_access(self.token))
        self.assertEqual(self.post(self.token).status_code, 401)

    def test_web_and_android_share_the_upload_limit(self) -> None:
        provider = MemorySmsProvider()
        proof = {"phone": self.owner.phone_normalized, "request_id": str(uuid4())}
        with (
            override_settings(LOGIN_SMS_PROVIDER=provider),
            patch("accounts.otp.now", return_value=now() + timedelta(minutes=16)),
        ):
            for step in ("request", "verify"):
                if step == "verify":
                    proof.update(
                        code=provider.messages[-1].code, attempt_id=str(uuid4())
                    )
                r = self.client.post(
                    "/auth/otp/" + step,
                    proof,
                    secure=True,
                    content_type="application/json",
                    HTTP_ORIGIN="https://testserver",
                    HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
                )
                self.assertIn(r.status_code, (202, 204))
        with (
            patch("accounts.otp.CATALOG_UPLOADS", 1),
            patch("accounts.otp.now", return_value=now() + timedelta(minutes=16)),
        ):
            self.assertEqual(
                self.post("", media="text/csv; charset=UTF-8").status_code, 200
            )
            self.client = Client(enforce_csrf_checks=True)
            self.client.get("/auth/csrf", secure=True)
            self.assertEqual(self.post(self.token).status_code, 429)
