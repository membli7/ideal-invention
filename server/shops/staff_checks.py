"""Owner-only membership reads under the real application role."""

from unittest.mock import patch
from uuid import UUID

from django.db import connection
from django.test import Client, SimpleTestCase, override_settings

from accounts.android_tokens import issue_tokens
from accounts.models import User

from .models import Membership
from .permissions import Action
from .scope import shop_scope


def client(actor: int) -> Client:
    login = issue_tokens(User.objects.get(pk=UUID(int=actor)))
    return Client(HTTP_AUTHORIZATION="Bearer " + login.access)


@override_settings(ALLOWED_HOSTS=["testserver"])
class StaffReadTests(SimpleTestCase):
    databases = "__all__"

    def test_self_only_except_in_selected_owner_staff_scope(self) -> None:
        owner = User.objects.get(pk=UUID(int=1))
        shop = UUID(int=5)
        with shop_scope(owner, shop, Action.VIEW_SHOP):
            self.assertEqual(Membership.objects.get().user_id, owner.pk)
        with shop_scope(owner, shop, Action.MANAGE_STAFF):
            self.assertCountEqual(
                [m.user_id for m in Membership.objects.all()],
                [owner.pk, UUID(int=2)],
            )
            self.assertFalse(Membership.objects.exclude(shop_id=shop).exists())
        with shop_scope(owner, shop, Action.VIEW_SHOP):
            self.assertEqual(Membership.objects.get().user_id, owner.pk)
        self.assertFalse(Membership.objects.exists())

    def test_no_foreign_or_attendant_access(self) -> None:
        url = f"/shops/{UUID(int=5)}/memberships"
        self.assertEqual(Client().get(url, secure=True).status_code, 401)
        self.assertEqual(client(3).get(url, secure=True).status_code, 404)
        self.assertEqual(client(2).get(url, secure=True).status_code, 403)
        boss = client(1)
        self.assertEqual(
            boss.get(url, {"shop": str(UUID(int=6))}, secure=True).status_code, 400
        )
        result = boss.get(url, secure=True)
        self.assertEqual(result.status_code, 200)
        self.assertIn("no-store", result["Cache-Control"])
        rows = result.json()["memberships"]
        self.assertEqual(len(rows), 2)
        self.assertCountEqual([r["role"] for r in rows], ["owner", "attendant"])
        for row in rows:
            self.assertEqual(set(row), {"id", "user_id", "role", "active"})
            self.assertTrue(row["active"])

    def test_inactive_rows_and_owner_bound_pagination(self) -> None:
        boss = client(3)
        url = f"/shops/{UUID(int=6)}/memberships"
        other = f"/shops/{UUID(int=7)}/memberships"
        self.assertEqual(boss.get(other, secure=True).status_code, 403)
        with patch("shops.staff.PAGE_SIZE", 1):
            page = boss.get(url, secure=True).json()
            cursor = page["next"]
            self.assertTrue(cursor)
            last = boss.get(url, {"cursor": cursor}, secure=True).json()
            self.assertIsNone(last["next"])
            rows = page["memberships"] + last["memberships"]
            self.assertCountEqual([r["active"] for r in rows], [True, False])
            self.assertEqual(
                boss.get(url, {"cursor": cursor + "x"}, secure=True).status_code, 400
            )
            self.assertEqual(
                client(1).get(other, {"cursor": cursor}, secure=True).status_code, 400
            )

    def test_staff_flag_alone_is_not_authority(self) -> None:
        actor = User.objects.get(pk=UUID(int=3))
        with shop_scope(actor, UUID(int=7), Action.VIEW_SHOP):
            with connection.cursor() as cursor:
                cursor.execute("SELECT set_config('shop.staff', 'on', true)")
                cursor.execute("SELECT public.is_selected_shop_owner()")
                self.assertEqual(cursor.fetchone(), (False,))
            self.assertEqual(Membership.objects.get().user_id, actor.pk)
        self.assertFalse(Membership.objects.exists())
