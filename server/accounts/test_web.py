from __future__ import annotations

import json
from typing import TYPE_CHECKING
from uuid import uuid4

from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.test import Client, TransactionTestCase, override_settings

from .models import LoginChallenge, User
from .sms import MemorySmsProvider

if TYPE_CHECKING:
    from django.test.client import _MonkeyPatchedWSGIResponse

REQUEST = "/auth/otp/request"
VERIFY = "/auth/otp/verify"
LOGOUT = "/auth/logout"
ORIGIN = "https://testserver"
PHONE = "07" + "0" * 8


class BrowserLoginTests(TransactionTestCase):
    def setUp(self) -> None:
        self.browser = Client(enforce_csrf_checks=True)
        self.sms = MemorySmsProvider()
        self.enterContext(override_settings(LOGIN_SMS_PROVIDER=self.sms))
        self.payload = {"phone": PHONE, "request_id": str(uuid4())}
        response = self.browser.get("/auth/csrf", secure=True)
        self.assertEqual(response.status_code, 204)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertFalse(response.content)
        self.assertTrue(response.cookies["csrftoken"]["secure"])
        self.assertNotIn("sessionid", response.cookies)

    def post(
        self, path: str, data: object, forwarded: str = ""
    ) -> _MonkeyPatchedWSGIResponse:
        return self.browser.post(
            path,
            data=data,
            secure=True,
            content_type="application/json",
            HTTP_ORIGIN=ORIGIN,
            HTTP_X_CSRFTOKEN=self.browser.cookies["csrftoken"].value,
            HTTP_X_FORWARDED_FOR=forwarded,
        )

    def proof(self) -> dict[str, str]:
        self.assertEqual(self.post(REQUEST, self.payload).status_code, 202)
        return {
            **self.payload,
            "attempt_id": str(uuid4()),
            "code": self.sms.messages[-1].code,
        }

    def test_uniform_reply_for_existing_new_and_limited(self) -> None:
        for index in range(5):
            if index == 1:
                User.objects.create_user(PHONE)
            reply = self.post(REQUEST, {**self.payload, "request_id": str(uuid4())})
            self.assertEqual(reply.status_code, 202)
            self.assertFalse(reply.content)
            self.assertFalse(reply.cookies)
            self.assertIn("no-store", reply["Cache-Control"])
        self.assertEqual(len(self.sms.messages), 3)
        self.assertEqual(User.objects.count(), 1)

    def test_csrf_and_origin_required_for_all_browser_writes(self) -> None:
        for path in (REQUEST, VERIFY, LOGOUT):
            for origin, token in (
                (ORIGIN, ""),
                ("https://other.test", self.browser.cookies["csrftoken"].value),
            ):
                with self.subTest(path=path, origin=origin):
                    response = self.browser.post(
                        path,
                        data=self.payload,
                        content_type="application/json",
                        secure=True,
                        HTTP_ORIGIN=origin,
                        HTTP_X_CSRFTOKEN=token,
                    )
                    self.assertEqual(response.status_code, 403)
        self.assertFalse(self.sms.messages)
        self.assertFalse(LoginChallenge.objects.exists())

    def test_login_rotates_and_logout_revokes_session(self) -> None:
        old_session = self.browser.session
        old_session["untrusted"] = "marker"
        old_session.save()
        old_csrf = self.browser.cookies["csrftoken"].value
        payload = self.proof()
        response = self.post(VERIFY, payload)
        self.assertEqual(response.status_code, 204)
        self.assertFalse(response.content)
        self.assertIn("no-store", response["Cache-Control"])
        cookie = response.cookies["sessionid"]
        self.assertTrue(cookie["httponly"] and cookie["secure"])
        self.assertEqual(cookie["samesite"], "Lax")
        self.assertFalse(cookie.value == old_session.session_key)
        self.assertFalse(Session.objects.filter(pk=old_session.session_key).exists())
        self.assertFalse(self.browser.cookies["csrftoken"].value == old_csrf)
        self.assertNotIn("untrusted", self.browser.session)
        self.assertEqual(self.browser.session[SESSION_KEY], str(User.objects.get().pk))
        self.assertEqual(self.post(REQUEST, self.payload).status_code, 403)
        self.assertEqual(self.post(VERIFY, payload).status_code, 403)
        self.assertEqual(self.post(LOGOUT, {"user_id": str(uuid4())}).status_code, 400)
        self.assertEqual(self.post(LOGOUT, {}).status_code, 204)
        self.assertFalse(Session.objects.filter(pk=cookie.value).exists())
        self.assertEqual(self.post(LOGOUT, {}).status_code, 401)
        self.assertEqual(self.post(VERIFY, payload).status_code, 401)
        self.assertFalse(Session.objects.exists())

    def test_bad_proof_never_starts_a_session(self) -> None:
        payload = self.proof()
        wrong = str((int(payload["code"]) + 1) % 1000000).zfill(6)
        for data in (
            {**payload, "code": wrong},
            {**payload, "request_id": str(uuid4())},
        ):
            reply = self.post(VERIFY, data)
            self.assertEqual(reply.status_code, 401)
            self.assertFalse(reply.content)
            self.assertFalse(reply.cookies)
        self.assertFalse(User.objects.exists())

    def test_strict_schema_and_methods(self) -> None:
        data: object
        for path in (REQUEST, VERIFY, LOGOUT):
            self.assertEqual(self.browser.get(path, secure=True).status_code, 405)
        for data in (
            [],
            {},
            {**self.payload, "role": "owner"},
            {**self.payload, "shop_id": str(uuid4())},
            {**self.payload, "phone": True},
            {**self.payload, "phone": "invalid"},
            {**self.payload, "request_id": "invalid"},
            {**self.payload, "request_id": str(uuid4()).upper() + " "},
            {**self.payload, "request_id": "0" * 32},
            "{",
            '{"phone":"invalid",' + json.dumps(self.payload)[1:],
        ):
            self.assertEqual(self.post(REQUEST, data).status_code, 400)
        self.assertEqual(self.post(REQUEST, " " * 2048).status_code, 413)
        self.assertEqual(
            self.post(REQUEST + "?unexpected=x", self.payload).status_code, 400
        )
        self.assertEqual(self.post(VERIFY, self.payload).status_code, 400)
        self.assertFalse(self.sms.messages)

    def test_forwarding_header_cannot_change_peer(self) -> None:
        with self.assertNumQueries(0):
            response = self.browser.post(
                REQUEST,
                "{}",
                content_type="text/plain",
                secure=True,
                HTTP_ORIGIN=ORIGIN,
                HTTP_X_CSRFTOKEN=self.browser.cookies["csrftoken"].value,
            )
        self.assertEqual(response.status_code, 415)
        for index in range(11):
            self.post(
                REQUEST,
                {"phone": f"07{index:08d}", "request_id": str(uuid4())},
                forwarded=f"192.0.2.{index}",
            )
        self.assertEqual(len(self.sms.messages), 10)

    @override_settings(LOGIN_SMS_PROVIDER=None)
    def test_no_provider_fails_closed(self) -> None:
        for path in (REQUEST, VERIFY):
            self.assertEqual(self.post(path, self.payload).status_code, 503)
        self.assertFalse(self.sms.messages)
        self.assertFalse(User.objects.exists())

    def test_cookie_setup_is_read_only_and_never_grants_cross_origin_access(
        self,
    ) -> None:
        response = self.browser.get(
            "/auth/csrf", secure=True, HTTP_ORIGIN="https://other.test"
        )
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertNotIn("Access-Control-Allow-Credentials", response)
        self.assertEqual(self.post("/auth/csrf", {}).status_code, 405)
        self.assertEqual(
            self.browser.get("/auth/csrf?q=x", secure=True).status_code, 400
        )
        self.assertFalse(Session.objects.exists())

    def test_login_rejects_foreign_identity_fields_and_bad_numbers(self) -> None:
        proof = self.proof()
        for change in (
            {"user_id": str(uuid4())},
            {"shop_id": str(uuid4())},
            {"role": "owner"},
            {"phone": "not a number"},
            {"code": True},
        ):
            self.assertEqual(self.post(VERIFY, {**proof, **change}).status_code, 400)
        self.assertFalse(User.objects.exists())
        self.assertFalse(Session.objects.exists())

    def test_logout_cannot_end_another_browser_session(self) -> None:
        proof = self.proof()
        self.assertEqual(self.post(VERIFY, proof).status_code, 204)
        other = Client(enforce_csrf_checks=True)
        other.force_login(User.objects.get())
        other_key = other.session.session_key
        self.assertEqual(self.post(LOGOUT, {}).status_code, 204)
        self.assertTrue(Session.objects.filter(pk=other_key).exists())

    def test_development_outbox_has_bounded_retention(self) -> None:
        for _ in range(101):
            self.sms.send(PHONE, str(uuid4()))
        self.assertLessEqual(len(self.sms.messages), 100)
