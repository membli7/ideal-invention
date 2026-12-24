from uuid import UUID

from django.contrib.auth import get_user_model
from django.db.models import CharField
from django.test import SimpleTestCase

from accounts.models import User
from accounts.phone import InvalidPhone, normalize_phone


class IdentityTests(SimpleTestCase):
    def test_equivalent_mobile_formats_have_one_key(self) -> None:
        for prefix in ("1", "7"):
            national = prefix + "0" * 8
            expected = "+254" + national
            with self.subTest(prefix=prefix):
                for value in (
                    "0" + national,
                    "254" + national,
                    expected,
                    "0" + prefix + "00 000-000",
                ):
                    self.assertEqual(normalize_phone(value), expected)
                self.assertEqual(normalize_phone(expected), expected)

    def test_rejects_invalid_without_echo(self) -> None:
        invalid = (
            None,
            True,
            7,
            "",
            "7" * 9,
            "00" + "7" * 9,
            "0" + "2" * 9,
            "+255" + "7" * 9,
            "0" + "７" * 9,
            "0" + "7" * 8,
            "0" + "7" * 10,
            "0" + "7" * 9 + "\n",
            "0" + "7" * 9 + "x",
            "0" + " " * 100 + "7" * 9,
            "+2540" + "7" * 9,
        )
        for index, value in enumerate(invalid):
            with self.subTest(index=index):
                with self.assertRaises(InvalidPhone) as exc:
                    normalize_phone(value)
                self.assertFalse(exc.exception.args)

    def test_user_identity_has_no_default_password_or_phone_display(self) -> None:
        self.assertIs(get_user_model(), User)
        account = User(phone_normalized="+254" + "7" * 9)
        self.assertIsInstance(account.pk, UUID)
        self.assertFalse(account.has_usable_password())
        self.assertNotIn(account.phone_normalized, str(account))
        self.assertNotIn(account.phone_normalized, repr(account))
        phone = account._meta.get_field("phone_normalized")
        self.assertTrue(isinstance(phone, CharField) and phone.unique)

    def test_reject_misplaced_separators(self) -> None:
        for separator in ("-", "  ", "--", " - "):
            with self.subTest(separator=separator):
                for raw in (separator + "07" + "0" * 8, "07" + "0" * 8 + separator):
                    with self.assertRaises(InvalidPhone):
                        normalize_phone(raw)
