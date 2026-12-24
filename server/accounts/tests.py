from django.db import IntegrityError, transaction
from django.test import TestCase

from .models import User


class UserStorageTests(TestCase):
    def test_duplicate_aliases_collide_and_lookup_uses_canonical_key(self) -> None:
        national = "7" + "0" * 8
        account = User.objects.create_user("0" + national)
        self.assertFalse(account.has_usable_password())
        self.assertEqual(account.phone_normalized, "+254" + national)
        self.assertEqual(User.objects.get_by_natural_key("254" + national), account)
        with self.assertRaises(IntegrityError), transaction.atomic():
            User.objects.create_user("+254" + national)
        self.assertEqual(User.objects.count(), 1)

    def test_database_rejects_noncanonical_bulk_writes(self) -> None:
        for raw in ("0" + "7" * 9, "+254" + "2" * 9, ""):
            with (
                self.subTest(length=len(raw)),
                self.assertRaises(IntegrityError),
                transaction.atomic(),
            ):
                User.objects.bulk_create([User(phone_normalized=raw)])

    async def test_async_lookup_uses_the_same_key(self) -> None:
        national = "1" + "0" * 8
        user = await User.objects.acreate(phone_normalized="+254" + national)
        self.assertEqual(await User.objects.aget_by_natural_key("0" + national), user)
