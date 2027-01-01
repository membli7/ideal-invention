from django.test import SimpleTestCase

from shops.models import Membership
from shops.permissions import Action, allows


class RoleTests(SimpleTestCase):
    def test_each_action_has_an_explicit_role_decision(self) -> None:
        common = {Action.VIEW_SHOP, Action.RECORD_SALE, Action.RECEIVE_STOCK}
        owner_only = {
            Action.VIEW_COST,
            Action.VIEW_PROFIT,
            Action.EXPORT,
            Action.MANAGE_STAFF,
            Action.VIEW_AUDIT,
            Action.MANAGE_PRODUCTS,
            Action.MANAGE_SUPPLIERS,
            Action.MANAGE_PURCHASES,
            Action.ADJUST_STOCK,
            Action.MANAGE_LEDGER,
            Action.MANAGE_CREDIT,
        }
        self.assertEqual(set(Action), common | owner_only)
        self.assertEqual(set(Membership.Role.values), {"owner", "attendant"})
        for action in Action:
            with self.subTest(action=action):
                self.assertTrue(allows("owner", action))
                self.assertEqual(allows("attendant", action), action in common)
                for invalid in ("", "OWNER", "manager", "owner "):
                    self.assertFalse(allows(invalid, action))

    def test_untyped_actions_including_deletion_are_denied(self) -> None:
        invalid_actions: tuple[object, ...] = ("delete", "manage_staff", None, 1, {})
        for role in Membership.Role:
            for value in invalid_actions:
                with self.subTest(role=role, value=value):
                    self.assertFalse(allows(role, value))
