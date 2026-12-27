"""Revocations belong to the global account, never an individual shop."""

from datetime import timedelta

from django.db import ProgrammingError, transaction
from django.http import HttpRequest
from django.test import TransactionTestCase
from django.utils.timezone import now

from audit.models import DeviceRevocation

from .android_tokens import issue_tokens, revoke_access, rotate_refresh
from .devices import revoke_browser_device
from .models import Device, User


class DeviceHistoryTests(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("07" + "0" * 8)

    def test_browser_revoke_records_only_owned_device_once(self) -> None:
        device = Device.objects.create(
            user=self.user, expires_at=now() + timedelta(days=1)
        )
        other = User.objects.create_user("07" + "1" * 8)
        request = HttpRequest()
        request.session = self.client.session
        self.assertFalse(revoke_browser_device(request, other, device.pk))
        self.assertFalse(DeviceRevocation.objects.exists())
        for _ in range(2):
            self.assertTrue(revoke_browser_device(request, self.user, device.pk))
        device.refresh_from_db()
        event = DeviceRevocation.objects.get()
        self.assertEqual(event.device_id, device.pk)
        self.assertEqual(event.account_id, self.user.pk)
        self.assertEqual(event.occurred_at, device.revoked_at)
        self.assertEqual(event.reason, "DEVICE_REVOKED")

    def test_refresh_replay_and_sign_out_each_create_one_record(self) -> None:
        first = issue_tokens(self.user)
        second = issue_tokens(self.user)
        self.assertIsNotNone(rotate_refresh(first.refresh))
        self.assertFalse(DeviceRevocation.objects.exists())
        self.assertIsNone(rotate_refresh(first.refresh))
        self.assertFalse(revoke_access(first.access))
        self.assertTrue(revoke_access(second.access))
        self.assertFalse(revoke_access(second.access))
        self.assertEqual(
            DeviceRevocation.objects.filter(account_id=self.user.pk).count(), 2
        )

    def test_rollback_and_reactivation_protection(self) -> None:
        pair = issue_tokens(self.user)
        with self.assertRaises(ValueError), transaction.atomic():
            self.assertTrue(revoke_access(pair.access))
            self.assertEqual(DeviceRevocation.objects.count(), 1)
            raise ValueError
        self.assertFalse(DeviceRevocation.objects.exists())
        self.assertTrue(revoke_access(pair.access))
        with self.assertRaises(ProgrammingError), transaction.atomic():
            Device.objects.filter(user=self.user).update(revoked_at=None)
        self.assertEqual(DeviceRevocation.objects.count(), 1)
