from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch

from django.db import IntegrityError, connections, transaction
from django.test import TransactionTestCase
from django.utils.timezone import now

from .android_tokens import TokenPair, authenticate_access, issue_tokens, rotate_refresh
from .models import AndroidGrant, Device, User


class AndroidTokenTests(TransactionTestCase):
    def setUp(self) -> None:
        self.user = User.objects.create_user("07" + "0" * 8)

    def issue(self) -> TokenPair:
        return issue_tokens(self.user)

    def test_access_is_short_lived_and_distinct_from_refresh(self) -> None:
        start = now()
        with patch("accounts.android_tokens.now", return_value=start):
            tokens = self.issue()
        self.assertEqual(authenticate_access(tokens.access), self.user)
        self.assertIsNone(authenticate_access(tokens.refresh))
        self.assertIsNone(rotate_refresh(tokens.access))
        with patch(
            "accounts.android_tokens.now", return_value=start + timedelta(minutes=5)
        ):
            self.assertIsNone(authenticate_access(tokens.access))
            self.assertIsNotNone(rotate_refresh(tokens.refresh))

    def test_rotation_disables_previous_access_and_replay_revokes_family(self) -> None:
        first = self.issue()
        second = rotate_refresh(first.refresh)
        if second is None:
            self.fail("An unexpired refresh must rotate")
        self.assertIsNone(authenticate_access(first.access))
        self.assertEqual(authenticate_access(second.access), self.user)
        self.assertIsNone(rotate_refresh(first.refresh))
        self.assertIsNone(authenticate_access(second.access))
        self.assertIsNone(rotate_refresh(second.refresh))

    def test_stored_identifiers_and_repr_hide_credentials(self) -> None:
        tokens = self.issue()
        grant = AndroidGrant.objects.get()
        self.assertEqual(len(grant.access_digest), 64)
        self.assertEqual(len(grant.refresh_digest), 64)
        for raw in (tokens.access, tokens.refresh):
            self.assertFalse(raw in repr(tokens) or raw in repr(grant))
            self.assertFalse(raw in (grant.access_digest, grant.refresh_digest))

    def test_revocation_and_account_disabling_end_access(self) -> None:
        revoked = self.issue()
        target = AndroidGrant.objects.get().device.pk
        Device.objects.filter(pk=target).update(revoked_at=now())
        disabled = self.issue()
        self.assertIsNone(authenticate_access(revoked.access))
        self.assertIsNone(rotate_refresh(revoked.refresh))
        self.assertEqual(authenticate_access(disabled.access), self.user)
        User.objects.filter(pk=self.user.pk).update(is_active=False)
        self.assertIsNone(authenticate_access(disabled.access))
        self.assertIsNone(rotate_refresh(disabled.refresh))

    def test_bad_credentials_and_family_expiry(self) -> None:
        start = now()
        with patch("accounts.android_tokens.now", return_value=start):
            tokens = self.issue()
        for bad in (None, "invalid", tokens.access + "\n", "a" * 43):
            with self.subTest(length=len(bad or "")):
                self.assertIsNone(authenticate_access(bad))
                self.assertIsNone(rotate_refresh(bad))
        with patch(
            "accounts.android_tokens.now", return_value=start + timedelta(days=30)
        ):
            self.assertIsNone(rotate_refresh(tokens.refresh))

    def test_simultaneous_refresh_yields_one_pair_and_revokes_on_replay(self) -> None:
        tokens = self.issue()
        barrier = Barrier(2)

        def refresh(_: int) -> TokenPair | None:
            try:
                barrier.wait(timeout=10)
                return rotate_refresh(tokens.refresh)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            issued = [pair for pair in pool.map(refresh, [0, 1]) if pair is not None]
        self.assertEqual(len(issued), 1)
        self.assertIsNone(authenticate_access(issued[0].access))
        self.assertIsNone(rotate_refresh(issued[0].refresh))

    def test_first_grant_requires_active_user(self) -> None:
        self.user.is_active = False
        self.user.save(update_fields=["is_active"])
        with self.assertRaises(ValueError):
            self.issue()
        self.assertFalse(Device.objects.exists())

    def test_failed_rotation_leaves_original_pair_valid(self) -> None:
        original = self.issue()
        with (
            patch("accounts.android_tokens._new_pair", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            rotate_refresh(original.refresh)
        self.assertEqual(authenticate_access(original.access), self.user)
        self.assertIsNotNone(rotate_refresh(original.refresh))

    def test_database_allows_only_one_current_generation(self) -> None:
        pair = self.issue()
        grant = AndroidGrant.objects.get()
        with self.assertRaises(IntegrityError), transaction.atomic():
            AndroidGrant.objects.create(
                device=grant.device,
                access_digest="a" * 64,
                refresh_digest="b" * 64,
                access_expires_at=grant.access_expires_at,
            )
        self.assertEqual(authenticate_access(pair.access), self.user)
