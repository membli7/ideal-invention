"""Audit history uses real credentials and the restricted PostgreSQL role."""

from unittest.mock import patch
from uuid import UUID, uuid4

from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens, revoke_access
from accounts.models import User
from shops.creation import create_shop
from shops.permissions import Action
from shops.scope import shop_scope


@override_settings(ALLOWED_HOSTS=["testserver"])
class AuditHistoryTests(SimpleTestCase):
    databases = "__all__"

    def test_owner_can_read_creation_and_only_the_selected_shop(self) -> None:
        owner = User.objects.create_user("07" + "0" * 8)
        login = issue_tokens(owner)
        browser = Client(HTTP_AUTHORIZATION="Bearer " + login.access)
        first = create_shop(owner, uuid4(), "One")
        other = create_shop(owner, uuid4(), "Two")
        with shop_scope(owner, first, Action.VIEW_AUDIT) as actor:
            membership_id = actor.pk
        url = f"/shops/{first}/audit"
        response = browser.get(url, secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertIn("no-store", response["Cache-Control"])
        self.assertIsNone(response.json()["next"])
        rows = response.json()["events"]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            set(row), {"id", "action", "reason", "membership_id", "occurred_at"}
        )
        self.assertEqual(row["action"], "CREATE_SHOP")
        self.assertEqual(row["reason"], "CREATED")
        self.assertEqual(row["membership_id"], str(membership_id))
        self.assertTrue(row["occurred_at"].endswith("Z"))
        self.assertEqual(
            browser.get(url, {"shop": str(other)}, secure=True).status_code, 400
        )
        self.assertEqual(
            browser.get(url + "?cursor=x&cursor=y", secure=True).status_code, 400
        )
        self.assertTrue(revoke_access(login.access))
        self.assertEqual(browser.get(url, secure=True).status_code, 401)

    def test_denial_visibility_and_pagination(self) -> None:
        owner = issue_tokens(User.objects.get(pk=UUID(int=1)))
        attendant = issue_tokens(User.objects.get(pk=UUID(int=2)))
        first = f"/shops/{UUID(int=5)}/audit"
        foreign = f"/shops/{UUID(int=6)}/audit"
        other = f"/shops/{UUID(int=7)}/audit"
        boss = Client(HTTP_AUTHORIZATION="Bearer " + owner.access)
        staff = Client(HTTP_AUTHORIZATION="Bearer " + attendant.access)
        self.assertEqual(Client().get(first, secure=True).status_code, 401)
        self.assertEqual(boss.get(foreign, secure=True).status_code, 404)
        self.assertEqual(staff.get(foreign, secure=True).status_code, 404)
        for _ in range(2):
            denied = staff.get(first, secure=True)
            self.assertEqual(denied.status_code, 403)
            self.assertFalse(denied.content)
        with patch("audit.history.PAGE_SIZE", 1):
            page = boss.get(first, secure=True).json()
            self.assertEqual(len(page["events"]), 1)
            event = page["events"][0]
            self.assertEqual(
                (event["action"], event["reason"]), ("VIEW_AUDIT", "ROLE_DENIED")
            )
            cursor = page["next"]
            older = boss.get(first, {"cursor": cursor}, secure=True).json()["events"][0]
            self.assertNotEqual(older["id"], event["id"])
            self.assertEqual(
                boss.get(other, {"cursor": cursor}, secure=True).status_code, 400
            )
            self.assertEqual(
                boss.get(first, {"cursor": cursor + "x"}, secure=True).status_code, 400
            )
            self.assertEqual(
                staff.get(first, {"cursor": cursor}, secure=True).status_code, 403
            )
