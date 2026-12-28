"""Private product photos under the restricted application role."""

from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from django.db import IntegrityError, ProgrammingError, transaction

from audit.models import AuditEvent
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, SECOND, STAFF
from shops.scope import ShopNotVisible, shop_scope
from tests.test_product_photo import sample

from .changes import change_product
from .creation import create_product
from .creation_checks import details
from .models import Product, ProductPhoto
from .photo import InvalidPhoto
from .photo_store import save_photo


class PhotoStorageTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.data = sample()
        self.key = uuid4()

    def test_replay_replacement_and_archive(self) -> None:
        args = (OWNER, FIRST, self.product, self.key, 1, self.data)
        first = save_photo(*args)
        self.assertEqual(save_photo(*args), first)
        with self.assertRaises(RequestConflict):
            save_photo(OWNER, FIRST, self.product, self.key, 1, sample(10))
        with self.assertRaises(RequestConflict):
            save_photo(OWNER, FIRST, self.product, uuid4(), 1, self.data)
        second = save_photo(OWNER, FIRST, self.product, uuid4(), 2, sample(10))
        self.assertNotEqual(first, second)
        self.assertEqual(save_photo(*args), first)
        self.assertFalse(ProductPhoto.objects.exists())
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(Product.objects.get(pk=self.product).version, 3)
            self.assertIsNone(ProductPhoto.objects.get(pk=first).jpeg)
            self.assertEqual(
                AuditEvent.objects.filter(
                    subject_id=self.product, reason="EDITED"
                ).count(),
                2,
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                ProductPhoto.objects.filter(pk=second).delete()
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP):
            self.assertTrue(
                ProductPhoto.objects.filter(pk=second, jpeg__isnull=False).exists()
            )
        with shop_scope(OTHER, SECOND, Action.VIEW_SHOP):
            self.assertFalse(ProductPhoto.objects.filter(pk=second).exists())
        change_product(
            OWNER,
            FIRST,
            self.product,
            {"version": "3", "request_id": str(uuid4())},
            archive=True,
        )
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP):
            self.assertFalse(ProductPhoto.objects.filter(pk=second).exists())
        with self.assertRaises(RequestConflict):
            save_photo(OWNER, FIRST, self.product, uuid4(), 4, self.data)

    def test_access_checked_before_decode_and_invalid_image_does_not_write(
        self,
    ) -> None:
        with patch("catalog.photo_store.prepare_photo") as decode:
            with self.assertRaises(PermissionError):
                save_photo(STAFF, FIRST, self.product, self.key, 1, self.data)
            with self.assertRaises(ShopNotVisible):
                save_photo(OTHER, FIRST, self.product, self.key, 1, self.data)
            with self.assertRaises(ShopNotVisible):
                save_photo(OWNER, FIRST, uuid4(), self.key, 1, self.data)
            decode.assert_not_called()
        with self.assertRaises(InvalidPhoto):
            save_photo(OWNER, FIRST, self.product, self.key, 1, b"invalid")
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP):
            self.assertEqual(Product.objects.get(pk=self.product).version, 1)
            self.assertFalse(
                ProductPhoto.objects.filter(product_id=self.product).exists()
            )

    def test_direct_inserts_still_require_owner_and_current_product(self) -> None:
        with (
            shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as actor,
            self.assertRaises(ProgrammingError),
            transaction.atomic(),
        ):
            ProductPhoto.objects.create(
                shop_id=FIRST,
                actor=actor,
                product_id=self.product,
                request_id=self.key,
                base_version=1,
                digest="a" * 64,
                jpeg=self.data,
            )
        with (
            shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS) as actor,
            self.assertRaises(IntegrityError),
            transaction.atomic(),
        ):
            ProductPhoto.objects.create(
                shop_id=FIRST,
                actor=actor,
                product_id=self.product,
                request_id=self.key,
                base_version=2,
                digest="a" * 64,
                jpeg=self.data,
            )

    def test_retry_does_not_depend_on_decoder_availability(self) -> None:
        args = (OWNER, FIRST, self.product, self.key, 1, self.data)
        saved = save_photo(*args)
        with patch(
            "catalog.photo_store.prepare_photo", side_effect=InvalidPhoto
        ) as decode:
            self.assertEqual(save_photo(*args), saved)
            decode.assert_not_called()

    def test_concurrent_retries_store_one_photo_and_one_event(self) -> None:
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from uuid import UUID

        from django.db import connections

        from .photo import prepare_photo

        barrier = Barrier(2, timeout=10)

        def decode(raw: bytes) -> bytes:
            barrier.wait()
            return prepare_photo(raw)

        def upload() -> UUID:
            try:
                return save_photo(OWNER, FIRST, self.product, self.key, 1, self.data)
            finally:
                connections.close_all()

        with (
            patch("catalog.photo_store.prepare_photo", side_effect=decode),
            ThreadPoolExecutor(max_workers=2) as pool,
        ):
            results = [pool.submit(upload) for _ in range(2)]
            self.assertEqual(results[0].result(), results[1].result())
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(
                ProductPhoto.objects.filter(product_id=self.product).count(), 1
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    subject_id=self.product, reason="EDITED"
                ).count(),
                1,
            )
