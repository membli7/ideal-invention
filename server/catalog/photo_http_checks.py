"""Authenticated, short-lived access to one current product image."""

from __future__ import annotations

from datetime import timedelta
from time import time
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, SimpleTestCase, override_settings
from django.utils.timezone import now

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF
from tests.test_product_photo import sample

from .creation import create_product
from .creation_checks import details

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse


@override_settings(ALLOWED_HOSTS=["testserver"])
class PhotoHttpTests(SimpleTestCase):
    databases = "__all__"

    def setUp(self) -> None:
        self.enterContext(
            patch("accounts.otp.now", return_value=now() + timedelta(minutes=32))
        )
        self.client = Client(enforce_csrf_checks=True)
        self.client.get("/auth/csrf", secure=True)
        self.token, self.staff, self.other = [
            issue_tokens(User.objects.get(pk=user.pk)).access
            for user in (OWNER, STAFF, OTHER)
        ]
        self.product = create_product(OWNER, FIRST, details())
        self.path = f"/shops/{FIRST}/products/{self.product}/photo"
        self.key = str(uuid4())
        self.jpeg = sample()

    def post(
        self,
        token: str,
        *,
        version: str = "1",
        key: str | None = None,
        body: bytes | None = None,
        media: str = "image/jpeg",
        suffix: str = "",
    ) -> _MonkeyPatchedWSGIResponse:
        return self.client.post(
            self.path + suffix,
            self.jpeg if body is None else body,
            secure=True,
            content_type=media,
            headers={
                "Origin": "https://testserver",
                "X-CSRFToken": self.client.cookies["csrftoken"].value,
                "Authorization": "Bearer " + token,
                "Idempotency-Key": self.key if key is None else key,
                "X-Product-Version": version,
            },
        )

    def get(self, token: str, url: str) -> _MonkeyPatchedWSGIResponse:
        return self.client.get(
            url, secure=True, headers={"Authorization": "Bearer " + token}
        )

    def test_retries_and_short_lived_user_bound_link(self) -> None:
        self.assertEqual(self.get(self.token, self.path).status_code, 404)
        created = self.post(self.token)
        self.assertEqual(created.status_code, 201)
        self.assertEqual(self.post(self.token).json(), created.json())
        self.assertEqual(self.post(self.token, key=str(uuid4())).status_code, 409)
        reply = self.get(self.token, self.path)
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        url = reply.json()["url"]
        self.assertTrue(url.startswith(self.path + "?ticket="))
        photo = self.get(self.token, url)
        self.assertEqual(photo.status_code, 200)
        self.assertIn("no-store", photo["Cache-Control"])
        self.assertEqual(photo["Content-Type"], "image/jpeg")
        self.assertEqual(photo["X-Content-Type-Options"], "nosniff")
        self.assertTrue(photo.content.startswith(b"\xff\xd8"))
        self.assertEqual(self.get(self.staff, url).status_code, 404)
        self.assertEqual(self.get(self.other, url).status_code, 404)
        self.assertEqual(self.get(self.token, url + "x").status_code, 404)
        self.assertEqual(self.get(self.token, url + "&ticket=x").status_code, 400)
        with patch("django.core.signing.time.time", return_value=time() + 62):
            self.assertEqual(self.get(self.token, url).status_code, 404)
        staff_link = self.get(self.staff, self.path).json()["url"]
        self.assertEqual(self.get(self.staff, staff_link).status_code, 200)
        self.assertEqual(
            self.post(self.token, key=str(uuid4()), version="2").status_code, 201
        )
        self.assertEqual(self.get(self.staff, staff_link).status_code, 404)
        revoke_access(self.token)
        self.assertEqual(self.get(self.token, url).status_code, 401)

    def test_owner_required_and_malformed_or_unbounded_upload_rejected(self) -> None:
        self.assertEqual(self.post(self.staff).status_code, 403)
        self.assertEqual(self.post(self.other).status_code, 404)
        self.assertEqual(self.get(self.other, self.path).status_code, 404)
        self.assertEqual(
            self.get(self.staff, self.path + "?unknown=1").status_code, 400
        )
        self.assertEqual(self.post(self.token, body=b"invalid").status_code, 400)
        self.assertEqual(self.post(self.token, media="image/png").status_code, 415)
        self.assertEqual(self.post(self.token, body=bytes(2097153)).status_code, 413)
        self.assertEqual(self.post(self.token, key="bad").status_code, 400)
        self.assertEqual(self.post(self.token, version="01").status_code, 400)
        self.assertEqual(self.post(self.token, suffix="?unknown=1").status_code, 400)
        with patch("accounts.otp.CATALOG_UPLOADS", 1):
            self.assertEqual(self.post(self.token).status_code, 429)
        self.assertEqual(self.get(self.token, self.path).status_code, 404)

    def test_web_cookie_csrf_and_response_headers(self) -> None:
        sms = MemorySmsProvider()
        payload = {
            "phone": User.objects.get(pk=OWNER.pk).phone_normalized,
            "request_id": str(uuid4()),
        }
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            for step, expected in (("request", 202), ("verify", 204)):
                if step == "verify":
                    payload.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
                auth = self.client.post(
                    "/auth/otp/" + step,
                    payload,
                    secure=True,
                    content_type="application/json",
                    HTTP_ORIGIN="https://testserver",
                    HTTP_X_CSRFTOKEN=self.client.cookies["csrftoken"].value,
                )
                self.assertEqual(auth.status_code, expected)
        headers = {
            "Origin": "https://testserver",
            "Idempotency-Key": self.key,
            "X-Product-Version": "1",
        }

        def post() -> int:
            return self.client.post(
                self.path,
                self.jpeg,
                secure=True,
                content_type="image/jpeg",
                headers=headers,
            ).status_code

        self.assertEqual(post(), 403)
        headers["X-CSRFToken"] = self.client.cookies["csrftoken"].value
        self.assertEqual(post(), 201)
        link = self.client.get(self.path, secure=True).json()["url"]
        response = self.client.get(link, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("frame-ancestors 'none'", response["Content-Security-Policy"])
        self.assertEqual(response["Referrer-Policy"], "no-referrer")
