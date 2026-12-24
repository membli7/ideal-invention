from __future__ import annotations

from datetime import timedelta
from typing import TYPE_CHECKING
from unittest.mock import patch
from uuid import uuid4

from django.test import Client, TransactionTestCase, override_settings
from django.utils.timezone import now

from .android_tokens import issue_tokens
from .models import AndroidGrant, User
from .sms import MemorySmsProvider

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

VERIFY = "/auth/android/verify"
REFRESH = "/auth/android/refresh"
LOGOUT = "/auth/android/logout"
ORIGIN = "https://testserver"
PHONE = "07" + "0" * 8


class AndroidApiTests(TransactionTestCase):
    def setUp(self) -> None:
        self.app = Client(enforce_csrf_checks=True)
        self.sms = MemorySmsProvider()
        self.enterContext(override_settings(LOGIN_SMS_PROVIDER=self.sms))
        self.assertEqual(self.app.get("/auth/csrf", secure=True).status_code, 204)

    def post(
        self, path: str, data: object, bearer: str = "", forwarded: str = ""
    ) -> _MonkeyPatchedWSGIResponse:
        return self.app.post(
            path,
            data,
            secure=True,
            content_type="application/json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=self.app.cookies["csrftoken"].value,
            HTTP_AUTHORIZATION=f"Bearer {bearer}" if bearer else "",
            HTTP_X_FORWARDED_FOR=forwarded,
        )

    def proof(self) -> dict[str, str]:
        body = {"phone": PHONE, "request_id": str(uuid4())}
        self.assertEqual(self.post("/auth/otp/request", body).status_code, 202)
        return {**body, "attempt_id": str(uuid4()), "code": self.sms.messages[-1].code}

    def start(self) -> dict[str, str]:
        proof = self.proof()
        answer = self.post(VERIFY, proof)
        self.assertEqual(answer.status_code, 200)
        self.assertIn("no-store", answer["Cache-Control"])
        self.assertNotIn("sessionid", answer.cookies)
        self.assertEqual(self.post(VERIFY, proof).status_code, 401)
        self.assertEqual(self.post("/auth/otp/verify", proof).status_code, 401)
        tokens = answer.json()
        self.assertEqual(set(tokens), {"access", "refresh"})
        return {"access": str(tokens["access"]), "refresh": str(tokens["refresh"])}

    def test_verified_otp_refresh_and_logout(self) -> None:
        first = self.start()
        self.assertEqual(
            self.post(LOGOUT, {}, bearer=first["refresh"]).status_code, 401
        )
        self.assertEqual(
            self.post(REFRESH, {}, bearer=first["access"]).status_code, 401
        )
        reply = self.post(REFRESH, {}, bearer=first["refresh"])
        self.assertEqual(reply.status_code, 200)
        self.assertIn("no-store", reply["Cache-Control"])
        current = reply.json()
        self.assertEqual(self.post(LOGOUT, {}, bearer=first["access"]).status_code, 401)
        self.assertEqual(
            self.post(LOGOUT, {}, bearer=current["access"]).status_code, 204
        )
        self.assertEqual(
            self.post(REFRESH, {}, bearer=current["refresh"]).status_code, 401
        )
        self.assertEqual(
            self.post(LOGOUT, {}, bearer=current["access"]).status_code, 401
        )

    def test_replay_disables_replacement_access(self) -> None:
        first = self.start()
        reply = self.post(REFRESH, {}, bearer=first["refresh"])
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(
            self.post(REFRESH, {}, bearer=first["refresh"]).status_code, 401
        )
        self.assertEqual(
            self.post(LOGOUT, {}, bearer=reply.json()["access"]).status_code, 401
        )

    def test_csrf_is_required_for_native_writes(self) -> None:
        for path in (VERIFY, REFRESH, LOGOUT):
            response = self.app.post(
                path, {}, secure=True, content_type="application/json"
            )
            self.assertEqual(response.status_code, 403)
            self.assertEqual(self.app.get(path, secure=True).status_code, 405)
        self.assertFalse(AndroidGrant.objects.exists())

    def test_schema_and_unknown_proof_fail_without_credentials(self) -> None:
        proof = self.proof()
        for data in ({**proof, "user_id": str(uuid4())}, {**proof, "code": True}):
            self.assertEqual(self.post(VERIFY, data).status_code, 400)
        self.assertEqual(
            self.post(VERIFY, {**proof, "request_id": str(uuid4())}).status_code, 401
        )
        self.assertFalse(User.objects.exists())
        self.assertFalse(AndroidGrant.objects.exists())
        for path in (REFRESH, LOGOUT):
            self.assertEqual(self.post(path, {}).status_code, 401)
            self.assertEqual(
                self.post(path + "?token=placeholder", {}).status_code, 400
            )

    def test_refresh_throttle_ignores_forwarded_header(self) -> None:
        pair = self.start()
        for index in range(20):
            reply = self.post(
                REFRESH, {}, bearer="a" * 43, forwarded=f"192.0.2.{index}"
            )
            self.assertEqual(reply.status_code, 401)
        capped = self.post(REFRESH, {}, bearer=pair["refresh"], forwarded="192.0.2.99")
        self.assertEqual(capped.status_code, 429)
        self.assertEqual(AndroidGrant.objects.count(), 1)

    def test_logout_is_limited_to_device_proven_by_bearer(self) -> None:
        first = self.start()
        other_user = User.objects.create_user("01" + "0" * 8)
        unrelated = issue_tokens(other_user)
        foreign = AndroidGrant.objects.get(device__user=other_user).device.pk
        self.assertEqual(
            self.post(
                LOGOUT, {"device_id": str(foreign)}, bearer=first["access"]
            ).status_code,
            400,
        )
        self.assertEqual(self.post(LOGOUT, {}, bearer=first["access"]).status_code, 204)
        self.assertEqual(
            self.post(REFRESH, {}, bearer=unrelated.refresh).status_code, 200
        )

    def test_refresh_budget_recovers_after_the_window(self) -> None:
        pair = self.start()
        start = now()
        with patch("accounts.otp.now", return_value=start):
            for _ in range(20):
                self.assertEqual(
                    self.post(REFRESH, {}, bearer="a" * 43).status_code, 401
                )
            answer = self.post(REFRESH, {}, bearer=pair["refresh"])
            self.assertEqual(answer.status_code, 429)
            self.assertEqual(answer["Retry-After"], "900")
        with patch("accounts.otp.now", return_value=start + timedelta(minutes=15)):
            self.assertEqual(
                self.post(REFRESH, {}, bearer=pair["refresh"]).status_code, 200
            )

    @override_settings(LOGIN_SMS_PROVIDER=None)
    def test_verification_without_sms_provider_is_unavailable(self) -> None:
        self.assertEqual(self.post(VERIFY, {}).status_code, 503)
        self.assertFalse(AndroidGrant.objects.exists())
