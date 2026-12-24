from __future__ import annotations

import json
from typing import TYPE_CHECKING
from uuid import uuid4

from asgiref.sync import async_to_sync
from django.contrib.auth import SESSION_KEY
from django.contrib.sessions.models import Session
from django.test import AsyncClient, Client, TransactionTestCase, override_settings
from django.utils.timezone import now

from .android_tokens import authenticate_access, issue_tokens, rotate_refresh
from .devices import DEVICE_SESSION_KEY
from .models import Device, LoginChallenge, User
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

    def open_device(self, phone: str = PHONE) -> tuple[Client, str]:
        browser, payload = self.browser, self.payload
        self.browser = Client(enforce_csrf_checks=True)
        self.payload = {"phone": phone, "request_id": str(uuid4())}
        try:
            self.browser.get("/auth/csrf", secure=True)
            self.assertEqual(self.post(VERIFY, self.proof()).status_code, 204)
            reply = self.browser.get("/auth/devices", secure=True)
            self.assertEqual(reply.status_code, 200)
            self.assertIn("no-store", reply["Cache-Control"])
            devices = reply.json()["devices"]
            current = [entry for entry in devices if entry["current"]]
            self.assertEqual(len(current), 1)
            return self.browser, str(current[0]["id"])
        finally:
            self.browser, self.payload = browser, payload

    def test_owner_can_revoke_another_session_only_once(self) -> None:
        peer, peer_id = self.open_device()
        self.browser, current_id = self.open_device()
        reply = self.browser.get("/auth/devices", secure=True)
        self.assertEqual(
            {entry["id"] for entry in reply.json()["devices"]}, {peer_id, current_id}
        )
        revoke = f"/auth/devices/{peer_id}/revoke"
        for _ in range(2):
            self.assertEqual(self.post(revoke, {}).status_code, 204)
        old_key = peer.session.session_key
        self.assertEqual(peer.get("/auth/devices", secure=True).status_code, 401)
        self.assertFalse(Session.objects.filter(pk=old_key).exists())
        self.assertEqual(
            self.browser.get("/auth/devices", secure=True).status_code, 200
        )

    def test_foreign_device_is_hidden_and_cannot_be_revoked(self) -> None:
        peer, peer_id = self.open_device("01" + "0" * 8)
        self.browser, current_id = self.open_device()
        devices = self.browser.get("/auth/devices", secure=True).json()["devices"]
        self.assertEqual([entry["id"] for entry in devices], [current_id])
        for target in (peer_id, str(uuid4())):
            self.assertEqual(
                self.post(f"/auth/devices/{target}/revoke", {}).status_code, 404
            )
        self.assertEqual(peer.get("/auth/devices", secure=True).status_code, 200)

    def test_revoke_requires_auth_csrf_and_empty_payload(self) -> None:
        self.assertEqual(
            self.browser.get("/auth/devices", secure=True).status_code, 401
        )
        peer, peer_id = self.open_device()
        path = f"/auth/devices/{peer_id}/revoke"
        self.assertEqual(self.post(path, {}).status_code, 401)
        self.browser = peer
        self.assertEqual(self.browser.get(path, secure=True).status_code, 405)
        self.assertEqual(
            self.browser.post(
                path, {}, content_type="application/json", secure=True
            ).status_code,
            403,
        )
        self.assertEqual(self.post(path, {"owner": str(uuid4())}).status_code, 400)
        response = self.post(path, {})
        self.assertEqual(response.status_code, 204)
        self.assertEqual(response.cookies["sessionid"]["max-age"], 0)
        self.assertEqual(
            self.browser.get("/auth/devices", secure=True).status_code, 401
        )

    def test_unbound_legacy_session_requires_login_again(self) -> None:
        self.browser.force_login(User.objects.create_user(PHONE))
        self.assertEqual(
            self.browser.get("/auth/devices", secure=True).status_code, 401
        )
        self.assertFalse(Session.objects.exists())

    def test_logout_removes_current_device_from_other_sessions_list(self) -> None:
        peer, peer_id = self.open_device()
        self.browser, current_id = self.open_device()
        self.assertEqual(self.post(LOGOUT, {}).status_code, 204)
        listed = peer.get("/auth/devices", secure=True).json()["devices"]
        self.assertEqual([entry["id"] for entry in listed], [peer_id])
        self.assertNotEqual(peer_id, current_id)

    def test_expired_device_denied_through_asgi(self) -> None:
        browser, device_id = self.open_device()
        Device.objects.filter(pk=device_id).update(expires_at=now())
        api = AsyncClient()
        api.cookies = browser.cookies
        reply = async_to_sync(api.get)("/auth/devices", secure=True)
        self.assertEqual(reply.status_code, 401)
        self.assertFalse(Session.objects.exists())

    def test_malformed_and_foreign_session_bindings_are_denied(self) -> None:
        foreign, foreign_id = self.open_device("01" + "0" * 8)
        for binding in ("invalid", foreign_id):
            browser, _ = self.open_device()
            session = browser.session
            session[DEVICE_SESSION_KEY] = binding
            session.save()
            reply = browser.get("/auth/devices", secure=True)
            self.assertEqual(reply.status_code, 401)
            self.assertFalse(Session.objects.filter(pk=session.session_key).exists())
        self.assertEqual(foreign.get("/auth/devices", secure=True).status_code, 200)

    def test_browser_revocation_ends_android_credentials_for_same_account(self) -> None:
        self.browser, browser_id = self.open_device()
        user = User.objects.get()
        pair = issue_tokens(user)
        native = Device.objects.get(android_grants__isnull=False)
        codes = self.browser.get("/auth/devices", secure=True).json()["devices"]
        self.assertEqual({entry["id"] for entry in codes}, {browser_id, str(native.pk)})
        self.assertEqual(
            self.post(f"/auth/devices/{native.pk}/revoke", {}).status_code, 204
        )
        self.assertIsNone(authenticate_access(pair.access))
        self.assertIsNone(rotate_refresh(pair.refresh))
        self.assertEqual(
            self.browser.get("/auth/devices", secure=True).status_code, 200
        )
