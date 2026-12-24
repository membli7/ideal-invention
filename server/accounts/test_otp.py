from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from threading import Barrier
from unittest.mock import patch
from uuid import UUID, uuid4

from django.contrib.auth.hashers import check_password
from django.db import connections, transaction
from django.test import TransactionTestCase
from django.utils.timezone import now

from .models import LoginChallenge, User
from .otp import request_login, verify_login
from .sms import MemorySmsProvider

PHONE = "07" + "0" * 8
ALIAS = "+254" + PHONE[1:]
IP = "192.0.2.1"


def wrong(code: str) -> str:
    return str((int(code) + 1) % 1000000).zfill(6)


class LoginTests(TransactionTestCase):
    def setUp(self) -> None:
        self.sms = MemorySmsProvider()
        self.key = uuid4()

    def issue(self) -> str:
        request_login(PHONE, IP, self.key, self.sms)
        return self.sms.messages[-1].code

    def verify(self, code: str, attempt: UUID | None = None) -> User | None:
        return verify_login(ALIAS, IP, self.key, attempt or uuid4(), code)

    def test_delivery_after_commit_and_single_use(self) -> None:
        with transaction.atomic():
            self.assertIsNone(request_login(PHONE, IP, self.key, self.sms))
            self.assertFalse(self.sms.messages)
        code = self.sms.messages[0].code
        self.assertTrue(code.isascii() and code.isdigit() and len(code) == 6)
        self.assertTrue(self.sms.messages[0].phone == ALIAS)
        self.assertFalse(
            code in repr(self.sms.messages) or ALIAS in repr(self.sms.messages)
        )
        record = LoginChallenge.objects.get(pk=self.key)
        self.assertTrue(check_password(code, record.code_hash))
        self.assertFalse(User.objects.exists())
        user = self.verify(code)
        self.assertIsNotNone(user)
        self.assertEqual(user, User.objects.get(phone_normalized=ALIAS))
        self.assertIsNone(self.verify(code))
        record.refresh_from_db()
        self.assertFalse(record.code_hash)

    def test_no_delivery_on_rollback(self) -> None:
        with transaction.atomic():
            request_login(PHONE, IP, self.key, self.sms)
            transaction.set_rollback(True)
        self.assertFalse(self.sms.messages)
        self.assertFalse(LoginChallenge.objects.exists())

    def test_request_does_not_lookup_accounts_or_change_reply(self) -> None:
        with patch.object(User.objects, "get", side_effect=AssertionError):
            self.assertIsNone(request_login(PHONE, IP, self.key, self.sms))
        user = User.objects.create_user(PHONE)
        self.assertIsNone(request_login(ALIAS, IP, uuid4(), self.sms))
        self.assertEqual(len(self.sms.messages), 2)
        self.assertEqual(User.objects.count(), 1)
        self.assertTrue(user.is_active)

    def test_duplicate_request_and_resend(self) -> None:
        code = self.issue()
        request_login(ALIAS, IP, self.key, self.sms)
        self.assertEqual(len(self.sms.messages), 1)
        request_login(ALIAS, IP, uuid4(), self.sms)
        self.assertEqual(len(self.sms.messages), 2)
        self.assertIsNone(self.verify(code))

    def test_challenge_is_bound_to_phone_and_disabled_user_cannot_login(self) -> None:
        user = User.objects.create_user(PHONE)
        user.is_active = False
        user.save()
        code = self.issue()
        self.assertIsNone(verify_login("01" + "0" * 8, IP, self.key, uuid4(), code))
        self.assertIsNone(self.verify(code))
        self.assertEqual(User.objects.count(), 1)
        user.is_active = True
        user.save()
        self.assertIsNone(self.verify(code))

    def test_expiry_is_exclusive(self) -> None:
        start = now()
        with patch("accounts.otp.now", return_value=start):
            code = self.issue()
        with patch("accounts.otp.now", return_value=start + timedelta(minutes=5)):
            self.assertIsNone(self.verify(code))
        self.assertFalse(User.objects.exists())

    def test_retry_cannot_test_another_code_or_use_an_extra_attempt(self) -> None:
        code = self.issue()
        attempt = uuid4()
        for _ in range(6):
            self.assertIsNone(self.verify(wrong(code), attempt))
        self.assertIsNone(self.verify(code, attempt))
        self.assertIsNotNone(self.verify(code))

    def test_attempt_exhaustion_survives_resend_and_ip_change(self) -> None:
        code = self.issue()
        for _ in range(5):
            self.assertIsNone(self.verify(wrong(code)))
        self.assertFalse(LoginChallenge.objects.get(pk=self.key).code_hash)
        self.assertIsNone(self.verify(code))
        self.key = uuid4()
        request_login(ALIAS, "192.0.2.2", self.key, self.sms)
        self.assertEqual(len(self.sms.messages), 1)
        self.assertFalse(User.objects.exists())

    def test_send_quota_follows_canonical_phone_then_recovers(self) -> None:
        start = now()
        with patch("accounts.otp.now", return_value=start):
            for index in range(4):
                request_login(
                    PHONE if index % 2 else ALIAS, f"192.0.2.{index}", uuid4(), self.sms
                )
        self.assertEqual(len(self.sms.messages), 3)
        with patch("accounts.otp.now", return_value=start + timedelta(minutes=15)):
            self.issue()
        self.assertEqual(len(self.sms.messages), 4)

    def test_ip_quota_shared_by_ipv4_and_mapped_ipv6(self) -> None:
        for index in range(11):
            request_login(
                f"07{index:08d}",
                IP if index < 10 else "::ffff:" + IP,
                uuid4(),
                self.sms,
            )
        self.assertEqual(len(self.sms.messages), 10)

    def test_parallel_verification_has_one_winner(self) -> None:
        code = self.issue()
        barrier = Barrier(2)

        def submit(index: int) -> bool:
            try:
                barrier.wait(timeout=10)
                return (
                    verify_login(PHONE, f"192.0.2.{index}", self.key, uuid4(), code)
                    is not None
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            self.assertEqual(sum(pool.map(submit, [1, 2])), 1)
        self.assertEqual(User.objects.count(), 1)

    def test_failed_delivery_invalidates_the_challenge(self) -> None:
        from .sms import SmsDeliveryError

        with patch.object(self.sms, "send", side_effect=SmsDeliveryError):
            self.assertIsNone(request_login(PHONE, IP, self.key, self.sms))
        self.assertFalse(LoginChallenge.objects.get(pk=self.key).code_hash)

    def test_ip_verification_quota_includes_unknown_tickets(self) -> None:
        code = self.issue()
        for _ in range(20):
            self.assertIsNone(verify_login(PHONE, IP, uuid4(), uuid4(), code))
        self.assertIsNone(self.verify(code))
        self.assertIsNotNone(verify_login(PHONE, "192.0.2.2", self.key, uuid4(), code))

    def test_malformed_inputs_do_not_send(self) -> None:
        for peer in ("", "not-an-ip", "192.0.2.1, 192.0.2.2", "fe80::1%eth0"):
            with self.subTest(peer=peer), self.assertRaises(ValueError):
                request_login(PHONE, peer, self.key, self.sms)
        self.assertFalse(self.sms.messages)
        code = self.issue()
        for bad in ("", code + " ", code + "\n", "１" * 6):
            self.assertIsNone(self.verify(bad))
        self.assertIsNotNone(self.verify(code))

    def test_invalid_operation_ids_rejected_before_work(self) -> None:
        invalid = UUID(int=0)
        with self.assertRaises(ValueError):
            request_login(PHONE, IP, invalid, self.sms)
        self.assertFalse(self.sms.messages)
        code = self.issue()
        with self.assertRaises(ValueError):
            self.verify(code, invalid)
        self.assertIsNotNone(self.verify(code))

    def test_duplicate_request_id_cannot_allocate_new_phone_budgets(self) -> None:
        from .models import LoginBudget

        self.issue()
        before = LoginBudget.objects.count()
        request_login("01" + "0" * 8, IP, self.key, self.sms)
        self.assertEqual(LoginBudget.objects.count(), before)
        self.assertEqual(len(self.sms.messages), 1)

    def test_parallel_issue_delivers_once(self) -> None:
        barrier = Barrier(2)

        def submit(index: int) -> None:
            try:
                barrier.wait(timeout=10)
                request_login(PHONE, f"192.0.2.{index}", self.key, self.sms)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            list(pool.map(submit, [1, 2]))
        self.assertEqual(len(self.sms.messages), 1)
        self.assertEqual(LoginChallenge.objects.count(), 1)
