"""Run against the restricted login with isolated CI fixtures."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

from audit.models import AuditEvent
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, SECOND, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .creation import create_product
from .models import Product
from .runtime_checks import item


def details() -> dict[str, str]:
    return {
        "request_id": str(uuid4()),
        "name_en": "Tea",
        "name_sw": "Chai",
        "unit": "kg",
        "barcode": "",
        "sell_price_cents": "2550",
        "reorder_thousandths": "3250",
    }


class ProductCreationTests(TestCase):
    def test_create_repeat_and_conflict(self) -> None:
        data = details()
        key = create_product(OWNER, FIRST, data)
        self.assertEqual(key, UUID(data["request_id"]))
        self.assertEqual(
            create_product(OWNER, FIRST, dict(reversed(data.items()))), key
        )
        for field, value in (
            ("name_en", "Tea 2"),
            ("name_sw", "Chai 2"),
            ("barcode", "012"),
            ("unit", "g"),
            ("sell_price_cents", "1"),
            ("reorder_thousandths", "0"),
        ):
            with self.subTest(field=field), self.assertRaises(RequestConflict):
                create_product(OWNER, FIRST, {**data, field: value})
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT) as actor:
            row = Product.objects.get(pk=key)
            self.assertEqual(
                (row.name_en, row.name_sw, row.unit), ("Tea", "Chai", "kg")
            )
            self.assertEqual(
                (row.sell_price_cents, row.reorder_level), (2550, Decimal("3.250"))
            )
            self.assertIsNone(row.barcode)
            self.assertFalse(row.is_archived)
            event = AuditEvent.objects.get(shop_id=FIRST, subject_id=key)
            self.assertEqual(
                (event.membership_id, event.action, event.reason),
                (actor.pk, "MANAGE_PRODUCTS", "CREATED"),
            )
            with self.assertRaises(ProgrammingError) as failure, transaction.atomic():
                AuditEvent.objects.create(
                    shop_id=FIRST,
                    membership=actor,
                    subject_id=uuid4(),
                    action="MANAGE_PRODUCTS",
                    reason="CREATED",
                )
            self.assertIsInstance(failure.exception.__cause__, InsufficientPrivilege)

    def test_reauthorize_replay_and_hide_foreign_rows(self) -> None:
        data = details()
        key = create_product(OWNER, FIRST, data)
        with self.assertRaises(PermissionError):
            create_product(STAFF, FIRST, data)
        with self.assertRaises(ShopNotVisible):
            create_product(OTHER, FIRST, data)
        with self.assertRaises(RequestConflict):
            create_product(OWNER, THIRD, data)
        with self.assertRaises(RequestConflict):
            create_product(OTHER, SECOND, data)
        with shop_scope(OTHER, SECOND, Action.VIEW_AUDIT):
            self.assertFalse(Product.objects.filter(pk=key).exists())
            self.assertFalse(AuditEvent.objects.filter(subject_id=key).exists())

    def test_barcode_conflict_is_atomic_and_scoped(self) -> None:
        data = {**details(), "barcode": "000012345"}
        create_product(OWNER, FIRST, data)
        second = {**data, "request_id": str(uuid4())}
        with self.assertRaises(RequestConflict):
            create_product(OWNER, FIRST, second)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertFalse(Product.objects.filter(pk=second["request_id"]).exists())
            self.assertFalse(
                AuditEvent.objects.filter(subject_id=second["request_id"]).exists()
            )
        create_product(OWNER, THIRD, second)

    def test_concurrent_retries(self) -> None:
        data = details()
        barrier = Barrier(2, timeout=10)

        def submit() -> UUID:
            try:
                barrier.wait()
                return create_product(OWNER, FIRST, data)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(submit) for _ in range(2)]
            ids = [job.result(timeout=15) for job in jobs]
        self.assertEqual(ids, [UUID(data["request_id"])] * 2)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(AuditEvent.objects.filter(subject_id=ids[0]).count(), 1)
            self.assertEqual(Product.objects.filter(pk=ids[0]).count(), 1)

    def test_rollback_removes_the_product_and_event(self) -> None:
        product = item()
        with (
            self.assertRaises(RuntimeError),
            shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS),
        ):
            product.save(force_insert=True)
            self.assertTrue(AuditEvent.objects.filter(subject_id=product.pk).exists())
            raise RuntimeError
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertFalse(Product.objects.filter(pk=product.pk).exists())
            self.assertFalse(AuditEvent.objects.filter(subject_id=product.pk).exists())
