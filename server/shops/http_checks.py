"""Exercise both login paths with the isolated runtime database login."""

from datetime import timedelta
from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings
from django.utils.timezone import now

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from accounts.sms import MemorySmsProvider


@override_settings(ALLOWED_HOSTS=["testserver"])
class ShopListTests(SimpleTestCase):
    databases = "__all__"

    def test_anonymous_does_not_discover_shops(self) -> None:
        self.assertEqual(Client().get("/shops", secure=True).status_code, 401)

    def test_owner_session_is_scoped_and_rejects_ambiguous_credentials(self) -> None:
        sms = MemorySmsProvider()
        browser = Client(enforce_csrf_checks=True)
        browser.get("/auth/csrf", secure=True)
        payload = {"phone": "07" + "0" * 7 + "1", "request_id": str(uuid4())}
        headers = {
            "Origin": "https://testserver",
            "X-CSRFToken": browser.cookies["csrftoken"].value,
        }
        with override_settings(LOGIN_SMS_PROVIDER=sms):
            response = browser.post(
                "/auth/otp/request",
                payload,
                content_type="application/json",
                secure=True,
                headers=headers,
            )
            self.assertEqual(response.status_code, 202)
            payload.update(code=sms.messages[-1].code, attempt_id=str(uuid4()))
            response = browser.post(
                "/auth/otp/verify",
                payload,
                content_type="application/json",
                secure=True,
                headers=headers,
            )
            self.assertEqual(response.status_code, 204)
        response = browser.get("/shops", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertEqual(
            response.json(),
            {
                "shops": [
                    {"id": str(UUID(int=i)), "name": f"Test shop {i}"} for i in (5, 7)
                ],
                "next": None,
            },
        )
        self.assertEqual(browser.get("/shops?user=3", secure=True).status_code, 400)
        self.assertEqual(
            browser.get(
                "/shops", secure=True, HTTP_AUTHORIZATION="Bearer junk"
            ).status_code,
            401,
        )
        pair = issue_tokens(User.objects.get(pk=UUID(int=3)))
        self.assertEqual(
            browser.get(
                "/shops", secure=True, HTTP_AUTHORIZATION="Bearer " + pair.access
            ).status_code,
            401,
        )
        self.assertEqual(
            browser.generic("GET", "/shops", data="{}", secure=True).status_code, 400
        )
        with patch("accounts.devices.now", return_value=now() + timedelta(days=2)):
            self.assertEqual(browser.get("/shops", secure=True).status_code, 401)

    def test_attendant_sees_only_active_shop_until_expiry_or_revocation(self) -> None:
        pair = issue_tokens(User.objects.get(pk=UUID(int=2)))
        app = Client()
        headers = {"Authorization": "Bearer " + pair.access}
        response = app.get("/shops", secure=True, headers=headers)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {"shops": [{"id": str(UUID(int=5)), "name": "Test shop 5"}], "next": None},
        )
        self.assertEqual(
            app.get(
                "/shops", secure=True, HTTP_AUTHORIZATION="Bearer " + pair.refresh
            ).status_code,
            401,
        )
        with patch(
            "accounts.android_tokens.now", return_value=now() + timedelta(minutes=6)
        ):
            self.assertEqual(
                app.get("/shops", secure=True, headers=headers).status_code, 401
            )
        self.assertTrue(revoke_access(pair.access))
        self.assertEqual(
            app.get("/shops", secure=True, headers=headers).status_code, 401
        )

    def test_cursor_cannot_be_tampered_with_or_transferred(self) -> None:
        first = issue_tokens(User.objects.get(pk=UUID(int=1)))
        other = issue_tokens(User.objects.get(pk=UUID(int=3)))
        app = Client()
        headers = {"Authorization": "Bearer " + first.access}
        with patch("shops.listing.PAGE_SIZE", 1):
            page = app.get("/shops", secure=True, headers=headers).json()
            self.assertEqual([r["name"] for r in page["shops"]], ["Test shop 5"])
            cursor = page["next"]
            second = app.get("/shops", {"cursor": cursor}, secure=True, headers=headers)
            self.assertEqual(
                second.json(),
                {
                    "shops": [{"id": str(UUID(int=7)), "name": "Test shop 7"}],
                    "next": None,
                },
            )
            for invalid in ("", cursor + "x", "x" * 513, [cursor, cursor]):
                self.assertEqual(
                    app.get(
                        "/shops", {"cursor": invalid}, secure=True, headers=headers
                    ).status_code,
                    400,
                )
            self.assertEqual(
                app.get(
                    "/shops",
                    {"cursor": cursor},
                    secure=True,
                    HTTP_AUTHORIZATION="Bearer " + other.access,
                ).status_code,
                400,
            )

    def test_account_without_memberships_gets_no_rows(self) -> None:
        user = User.objects.create_user("07" + "0" * 7 + "4")
        pair = issue_tokens(user)
        reply = Client().get(
            "/shops", secure=True, HTTP_AUTHORIZATION="Bearer " + pair.access
        )
        self.assertEqual(reply.status_code, 200)
        self.assertEqual(reply.json(), {"shops": [], "next": None})
