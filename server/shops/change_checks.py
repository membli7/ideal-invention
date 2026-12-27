"""Attendant grants are scoped, revocable and atomic with their history."""

from concurrent.futures import ThreadPoolExecutor
from itertools import count
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import ProgrammingError, connections
from psycopg.errors import InsufficientPrivilege

from accounts.models import User
from audit.models import AuditEvent

from .changes import change_staff
from .creation import RequestConflict, create_shop
from .models import Membership, StaffChange
from .permissions import Action
from .scope import ShopNotVisible, my_shops, shop_scope

phones = count(10000000)


class ChangeTests(TestCase):
    def setUp(self) -> None:
        self.owner = User.objects.create_user("07" + str(next(phones)))
        self.staff = User.objects.create_user("07" + str(next(phones)))
        self.other = User.objects.create_user("07" + str(next(phones)))
        self.shop = create_shop(self.owner, uuid4(), "Shop")
        self.foreign = create_shop(self.other, uuid4(), "Other")

    def test_grant_revoke_replay_and_reactivate(self) -> None:
        key = uuid4()
        member_id = change_staff(self.owner, self.shop, key, self.staff.pk, True)
        with shop_scope(self.staff, self.shop, Action.RECORD_SALE) as member:
            self.assertEqual(member.pk, member_id)
            self.assertEqual(member.role, "attendant")
        self.assertEqual(
            change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False),
            member_id,
        )
        self.assertEqual(
            change_staff(self.owner, self.shop, key, self.staff.pk, True), member_id
        )
        with (
            self.assertRaises(ShopNotVisible),
            shop_scope(self.staff, self.shop, Action.RECORD_SALE),
        ):
            self.fail("Stale access after removal")
        self.assertFalse(my_shops(self.staff))
        with self.assertRaises(RequestConflict):
            change_staff(self.owner, self.shop, key, self.other.pk, True)
        self.assertEqual(
            change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True), member_id
        )
        with shop_scope(self.owner, self.shop, Action.VIEW_AUDIT) as actor:
            events = AuditEvent.objects.filter(subject_id=member_id, membership=actor)
            self.assertCountEqual(
                [e.reason for e in events], ["GRANTED", "REVOKED", "GRANTED"]
            )
        self.assertFalse(StaffChange.objects.exists())

    def test_no_owner_changes_foreign_writes_or_role_escalation(self) -> None:
        with self.assertRaises(PermissionError):
            change_staff(self.owner, self.shop, uuid4(), self.owner.pk, False)
        with self.assertRaises(ShopNotVisible):
            change_staff(self.owner, self.foreign, uuid4(), self.staff.pk, True)
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        with self.assertRaises(PermissionError):
            change_staff(self.staff, self.shop, uuid4(), self.other.pk, True)
        self.assertEqual([s.pk for s in my_shops(self.other)], [self.foreign])
        with (
            self.assertRaises(ProgrammingError) as exc,
            shop_scope(self.staff, self.shop, Action.VIEW_SHOP) as member,
        ):
            StaffChange.objects.create(
                shop_id=self.shop,
                actor=member,
                request_id=uuid4(),
                user=self.other,
                target_id=uuid4(),
                active=True,
            )
        self.assertIsInstance(exc.exception.__cause__, InsufficientPrivilege)

    def test_simultaneous_grants_are_applied_once(self) -> None:
        key = uuid4()
        ready = Barrier(2, timeout=10)

        def grant() -> UUID:
            try:
                ready.wait()
                return change_staff(self.owner, self.shop, key, self.staff.pk, True)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            a, b = pool.submit(grant), pool.submit(grant)
            self.assertEqual(a.result(timeout=15), b.result(timeout=15))
        with shop_scope(self.owner, self.shop, Action.MANAGE_STAFF):
            self.assertEqual(Membership.objects.count(), 2)
            self.assertEqual(StaffChange.objects.count(), 1)
            self.assertEqual(AuditEvent.objects.filter(reason="GRANTED").count(), 1)

    def test_wrong_actor_and_rolled_back_grant_leave_no_access(self) -> None:
        key = uuid4()
        with shop_scope(self.other, self.foreign, Action.MANAGE_STAFF) as foreign_actor:
            foreign_id = foreign_actor.pk
        with (
            self.assertRaises(ProgrammingError) as exc,
            shop_scope(self.owner, self.shop, Action.MANAGE_STAFF),
        ):
            StaffChange.objects.create(
                shop_id=self.shop,
                actor_id=foreign_id,
                user=self.staff,
                target_id=uuid4(),
                active=True,
                request_id=key,
            )
        self.assertIsInstance(exc.exception.__cause__, InsufficientPrivilege)
        with (
            self.assertRaises(ValueError),
            shop_scope(self.owner, self.shop, Action.MANAGE_STAFF) as actor,
        ):
            StaffChange.objects.create(
                shop_id=self.shop,
                actor=actor,
                user=self.staff,
                target_id=uuid4(),
                active=True,
                request_id=key,
            )
            self.assertEqual(AuditEvent.objects.filter(reason="GRANTED").count(), 1)
            raise ValueError
        self.assertFalse(my_shops(self.staff))
        with shop_scope(self.owner, self.shop, Action.MANAGE_STAFF):
            self.assertFalse(AuditEvent.objects.filter(reason="GRANTED").exists())
            self.assertFalse(StaffChange.objects.exists())
        with self.assertRaises(ShopNotVisible):
            change_staff(self.owner, self.shop, key, self.staff.pk, False)
        change_staff(self.owner, self.shop, key, self.staff.pk, True)
        with self.assertRaises(RequestConflict):
            change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
