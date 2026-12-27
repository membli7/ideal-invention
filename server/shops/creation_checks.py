"""Creation under the disposable, non-owner database login."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connection, connections
from psycopg.errors import InsufficientPrivilege

from accounts.models import User
from audit.models import AuditEvent

from .creation import RequestConflict, create_shop
from .models import Membership, Shop, ShopCreation
from .permissions import Action
from .scope import _identity, my_shops, shop_scope


def account(digit: int) -> User:
    return User.objects.create_user("07" + "0" * 7 + str(digit))


class CreationTests(TestCase):
    def test_first_shop_repeat_conflict_and_second_shop(self) -> None:
        user = account(5)
        key = uuid4()
        first = create_shop(user, key, "Duka")
        self.assertEqual(create_shop(user, key, "Duka"), first)
        with self.assertRaises(RequestConflict):
            create_shop(user, key, "Other")
        with shop_scope(user, first, Action.VIEW_AUDIT) as owner:
            self.assertEqual(owner.role, "owner")
            self.assertEqual(Shop.objects.get().name, "Duka")
            event = AuditEvent.objects.get()
            self.assertEqual((event.action, event.reason), ("CREATE_SHOP", "CREATED"))
            self.assertEqual((event.membership_id, event.shop_id), (owner.pk, first))
        second = create_shop(user, uuid4(), "Duka")
        self.assertNotEqual(first, second)
        self.assertCountEqual([s.pk for s in my_shops(user)], [first, second])
        other = account(6)
        self.assertNotEqual(create_shop(other, key, "Duka"), first)
        with (
            self.assertRaises(PermissionError),
            shop_scope(other, first, Action.VIEW_SHOP),
        ):
            self.fail("Key reuse crossed accounts")
        self.assertFalse(ShopCreation.objects.exists())

    def test_concurrent_retries_create_once(self) -> None:
        user = account(7)
        key = uuid4()
        ready = Barrier(2, timeout=10)

        def submit() -> UUID:
            try:
                ready.wait()
                return create_shop(user, key, "Shop")
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            futures = [pool.submit(submit) for _ in range(2)]
            ids = [f.result(timeout=15) for f in futures]
        self.assertEqual(ids[0], ids[1])
        self.assertEqual([s.pk for s in my_shops(user)], [ids[0]])
        with shop_scope(user, ids[0], Action.VIEW_AUDIT):
            self.assertEqual(AuditEvent.objects.count(), 1)

    def test_attendant_cannot_bootstrap_or_claim_existing_shop(self) -> None:
        staff = User.objects.get(pk=UUID(int=2))
        with self.assertRaises(PermissionError):
            create_shop(staff, uuid4(), "Shop")
        for actor in (staff, User.objects.get(pk=UUID(int=1))):
            with self.assertRaises(ProgrammingError) as exc, _identity(staff):
                ShopCreation.objects.create(
                    user=actor, shop_id=uuid4(), request_id=uuid4(), name="Invalid"
                )
            self.assertIsInstance(exc.exception.__cause__, InsufficientPrivilege)
        self.assertEqual([s.pk for s in my_shops(staff)], [UUID(int=5)])

    def test_failed_transaction_leaves_no_shop_or_request(self) -> None:
        user = account(8)
        key = uuid4()
        shop = uuid4()
        with self.assertRaises(ValueError), _identity(user):
            ShopCreation.objects.create(
                user=user, shop_id=shop, request_id=key, name="Rollback"
            )
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT set_config('shop.shop_id', %s, true)", [str(shop)]
                )
            self.assertEqual(AuditEvent.objects.filter(shop_id=shop).count(), 1)
            self.assertTrue(Membership.objects.filter(shop_id=shop).exists())
            raise ValueError
        self.assertFalse(my_shops(user))
        self.assertNotEqual(create_shop(user, key, "Retry"), shop)

    def test_bootstrap_cannot_attach_to_an_existing_foreign_shop(self) -> None:
        owner = User.objects.get(pk=UUID(int=1))
        key = uuid4()
        with self.assertRaises(IntegrityError) as exc, _identity(owner):
            ShopCreation.objects.create(
                user=owner, shop_id=UUID(int=6), request_id=key, name="Taken"
            )
        self.assertEqual(getattr(exc.exception.__cause__, "sqlstate", None), "23505")
        with _identity(owner):
            self.assertFalse(ShopCreation.objects.filter(request_id=key).exists())
        self.assertEqual(
            [shop.pk for shop in my_shops(owner)], [UUID(int=5), UUID(int=7)]
        )

    def test_application_is_not_a_provisioning_role(self) -> None:
        with connection.cursor() as cursor:
            cursor.execute("""
                SELECT relrowsecurity, relforcerowsecurity, relowner = r.oid,
                    has_function_privilege('public.bootstrap_new_shop()', 'EXECUTE'),
                    has_table_privilege('shops_shop', 'INSERT'),
                    has_table_privilege('shops_membership', 'INSERT'),
                    has_table_privilege('shops_shopcreation', 'UPDATE'),
                    has_table_privilege('shops_shopcreation', 'DELETE')
                FROM pg_class c CROSS JOIN pg_roles r
                WHERE c.oid = 'shops_shopcreation'::regclass AND rolname = current_user
            """)
            self.assertEqual(
                cursor.fetchone(),
                (True, True, False, False, False, False, False, False),
            )
        with self.assertRaises(PermissionError):
            create_shop(User(id=uuid4()), uuid4(), "Missing")
