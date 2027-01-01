"""Run against the disposable shop_scope_test database as shop_app."""

from collections.abc import Iterator
from contextlib import contextmanager
from unittest import TestCase
from uuid import UUID

from django.apps import apps
from django.db import ProgrammingError, connection, transaction
from psycopg.errors import InsufficientPrivilege

from accounts.models import User
from audit.models import AuditEvent, DeviceRevocation

from .models import Membership, Shop
from .permissions import Action
from .scope import my_shops, shop_scope

OWNER = User(id=UUID(int=1))
STAFF = User(id=UUID(int=2))
OTHER = User(id=UUID(int=3))
FIRST = UUID(int=5)
SECOND = UUID(int=6)
THIRD = UUID(int=7)


class RuntimeTests(TestCase):
    def test_runtime_cannot_bypass_row_security(self) -> None:
        tables = {
            model._meta.db_table
            for app in (
                "shops",
                "audit",
                "catalog",
                "purchases",
                "ledger",
                "sales",
                "customers",
            )
            for model in apps.get_app_config(app).get_models()
        }
        self.assertEqual(
            tables,
            {
                "shops_shop",
                "ledger_account",
                "ledger_journalrecord",
                "ledger_ledgerentry",
                "sales_amountsalerecord",
                "sales_sale",
                "sales_saleline",
                "sales_itemreturn",
                "customers_customer",
                "customers_debtentry",
                "catalog_product",
                "catalog_productchange",
                "catalog_productphoto",
                "purchases_supplier",
                "purchases_purchase",
                "purchases_purchaseline",
                "purchases_stockreceipt",
                "purchases_stockreversal",
                "purchases_deliveryassignment",
                "purchases_deliveryitem",
                "purchases_deliveryconfirmation",
                "purchases_stockmovement",
                "shops_membership",
                "shops_shopcreation",
                "shops_staffchange",
                "audit_auditevent",
                "audit_devicerevocation",
            },
        )
        with connection.cursor() as cursor:
            cursor.execute(
                """
                SELECT c.relname FROM pg_class c
                WHERE c.relnamespace = 'public'::regnamespace AND c.relname = ANY(%s)
                AND c.relrowsecurity AND c.relforcerowsecurity AND row_security_active(c.oid)
                AND NOT pg_has_role(c.relowner, 'SET')
                AND NOT pg_has_role(c.relowner, 'USAGE')
                """,
                [sorted(tables)],
            )
            self.assertCountEqual([row[0] for row in cursor.fetchall()], tables)

    def test_runtime_cannot_inherit_or_assume_a_bypass_role(self) -> None:
        with connection.cursor() as cursor:
            cursor.execute(
                "SELECT current_user, has_schema_privilege('public', 'CREATE')"
            )
            self.assertEqual(cursor.fetchone(), ("shop_app", False))
            cursor.execute("""
                SELECT rolname FROM pg_roles
                WHERE (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb OR rolreplication)
                AND (pg_has_role(oid, 'SET') OR pg_has_role(oid, 'USAGE'))
            """)
            self.assertEqual(cursor.fetchall(), [])

    def test_identity_discovery_and_connection_reuse(self) -> None:
        self.assertFalse(Shop.objects.exists())
        self.assertFalse(Membership.objects.exists())
        self.assertEqual([s.pk for s in my_shops(OWNER)], [FIRST, THIRD])
        self.assertEqual([s.pk for s in my_shops(OTHER)], [SECOND, THIRD])
        self.assertEqual([s.pk for s in my_shops(STAFF)], [FIRST])
        self.assertFalse(Shop.objects.exists())
        self.assertFalse(Membership.objects.exists())

    def test_role_and_unscoped_orm_reads_are_confined(self) -> None:
        for user, role in ((OWNER, "owner"), (STAFF, "attendant")):
            with (
                self.subTest(role=role),
                shop_scope(user, FIRST, Action.VIEW_SHOP) as membership,
            ):
                self.assertEqual(membership.role, role)
                self.assertEqual(Shop.objects.get().pk, FIRST)
                self.assertEqual(Membership.objects.get().user_id, user.pk)
                self.assertFalse(Shop.objects.filter(pk=SECOND).exists())
                self.assertFalse(Shop.objects.filter(pk=THIRD).exists())
                self.assertFalse(Membership.objects.filter(shop_id=SECOND).exists())
        with (
            self.assertRaises(PermissionError),
            shop_scope(STAFF, SECOND, Action.RECORD_SALE),
        ):
            self.fail("Inactive member entered another shop")
        with (
            self.assertRaises(PermissionError),
            shop_scope(OWNER, SECOND, Action.MANAGE_STAFF),
        ):
            self.fail("Foreign owner entered another shop")
        self.assertFalse(Shop.objects.exists())

    def test_action_uses_role_in_selected_shop(self) -> None:
        for action in Action:
            with self.subTest(action=action):
                with shop_scope(OWNER, FIRST, action):
                    self.assertEqual(Shop.objects.get().pk, FIRST)
                if action in (
                    Action.VIEW_SHOP,
                    Action.RECORD_SALE,
                    Action.RECEIVE_STOCK,
                ):
                    with shop_scope(STAFF, FIRST, action):
                        self.assertEqual(Shop.objects.get().pk, FIRST)
                else:
                    with (
                        self.assertRaises(PermissionError),
                        shop_scope(STAFF, FIRST, action),
                    ):
                        self.fail("Attendant entered owner scope")
                self.assertFalse(Shop.objects.exists())

    def test_owner_authority_does_not_follow_account_to_another_shop(self) -> None:
        with shop_scope(OTHER, SECOND, Action.MANAGE_STAFF):
            self.assertEqual(Shop.objects.get().pk, SECOND)
        with shop_scope(OTHER, THIRD, Action.RECORD_SALE) as membership:
            self.assertEqual(membership.role, "attendant")
        with (
            self.assertRaises(PermissionError),
            shop_scope(OTHER, THIRD, Action.MANAGE_STAFF),
        ):
            self.fail("Owner authority crossed shop boundary")
        self.assertFalse(Membership.objects.exists())

    @contextmanager
    def denied_write(self) -> Iterator[None]:
        with self.assertRaises(ProgrammingError) as caught, transaction.atomic():
            yield
        self.assertIsInstance(caught.exception.__cause__, InsufficientPrivilege)

    def test_disabled_account_cannot_select_a_shop(self) -> None:
        inactive = User(id=OWNER.pk, is_active=False)
        with self.assertRaises(PermissionError):
            my_shops(inactive)
        with (
            self.assertRaises(PermissionError),
            shop_scope(inactive, FIRST, Action.VIEW_SHOP),
        ):
            self.fail("Disabled user entered shop")

    def test_writes_denied_even_with_known_ids(self) -> None:
        with shop_scope(STAFF, FIRST, Action.RECEIVE_STOCK):
            with self.denied_write():
                Membership.objects.filter(shop_id=FIRST).update(role="owner")
            with self.denied_write():
                Shop.objects.filter(pk=SECOND).update(name="Changed")
            with self.denied_write():
                Membership.objects.bulk_create(
                    [Membership(user=STAFF, shop_id=SECOND, role="owner")]
                )

    def test_nested_context_and_rollback_cannot_leak(self) -> None:
        with self.assertRaises(ValueError), shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            with (
                self.assertRaises(RuntimeError),
                shop_scope(OTHER, SECOND, Action.VIEW_SHOP),
            ):
                self.fail("Nested shop switch")
            self.assertEqual(Shop.objects.get().pk, FIRST)
            raise ValueError
        self.assertFalse(Shop.objects.exists())
        self.assertEqual([s.pk for s in my_shops(OTHER)], [SECOND, THIRD])

    def test_role_denial_survives_exit_but_history_is_owner_only(self) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            before = set(AuditEvent.objects.values_list("pk", flat=True))
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as employee:
            self.assertFalse(AuditEvent.objects.exists())
        with (
            self.assertRaises(PermissionError),
            shop_scope(STAFF, FIRST, Action.EXPORT),
        ):
            self.fail("Attendant entered export")
        self.assertFalse(AuditEvent.objects.exists())
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            event = AuditEvent.objects.exclude(pk__in=before).get()
            self.assertEqual(event.membership_id, employee.pk)
            self.assertEqual(event.shop_id, FIRST)
            self.assertEqual(event.action, "EXPORT")
            self.assertEqual(event.reason, "ROLE_DENIED")
            self.assertIsNotNone(event.occurred_at)
            with self.denied_write():
                AuditEvent.objects.filter(pk=event.pk).update(action="VIEW_COST")
            with self.denied_write():
                AuditEvent.objects.filter(pk=event.pk).delete()
            self.assertTrue(AuditEvent.objects.filter(pk=event.pk).exists())
        for user, shop in ((OTHER, SECOND), (OWNER, THIRD)):
            with shop_scope(user, shop, Action.VIEW_AUDIT):
                self.assertFalse(AuditEvent.objects.filter(pk=event.pk).exists())
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP):
            self.assertFalse(AuditEvent.objects.filter(pk=event.pk).exists())

    def test_audit_rejects_cross_shop_and_false_attribution(self) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP) as boss:
            pass
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as member:
            for shop, actor in ((SECOND, member), (FIRST, boss)):
                with self.subTest(shop=shop), self.denied_write():
                    AuditEvent.objects.create(
                        shop_id=shop,
                        membership=actor,
                        action="EXPORT",
                        reason="ROLE_DENIED",
                    )

    def test_login_grants_do_not_allow_identity_edits_or_deletion(self) -> None:
        with self.denied_write():
            User.objects.filter(pk=OWNER.pk).update(is_active=False)
        with self.denied_write():
            User.objects.filter(pk=OWNER.pk).update(phone_normalized="07" + "0" * 8)
        with connection.cursor() as cursor:
            cursor.execute("SELECT has_table_privilege('accounts_user', 'DELETE')")
            self.assertEqual(cursor.fetchone(), (False,))

    def test_shop_owner_cannot_access_global_revocations(self) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            with self.denied_write():
                DeviceRevocation.objects.exists()
            with connection.cursor() as cursor:
                cursor.execute("""
                    SELECT has_table_privilege('audit_devicerevocation', 'SELECT,INSERT,UPDATE,DELETE,TRUNCATE'),
                           has_function_privilege('public.record_device_revocation()', 'EXECUTE')
                """)
                self.assertEqual(cursor.fetchone(), (False, False))
