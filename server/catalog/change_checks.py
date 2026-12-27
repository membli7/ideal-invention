"""Product edit, archive, conflict and rollback against the application role."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest import TestCase
from uuid import uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction

from audit.models import AuditEvent
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .changes import change_product
from .creation import create_product
from .creation_checks import details
from .models import Product, ProductChange


class ChangeTests(TestCase):
    def setUp(self) -> None:
        self.original = details()
        self.product = create_product(OWNER, FIRST, self.original)
        self.edit = {
            **details(),
            "version": "1",
            "name_sw": "Chai mpya",
            "sell_price_cents": "3010",
            "barcode": uuid4().hex,
        }
        self.archive = {"request_id": str(uuid4()), "version": "2"}

    def test_retries_keep_latest_state_and_record_each_effect_once(self) -> None:
        self.assertEqual(change_product(OWNER, FIRST, self.product, self.edit), 2)
        self.assertEqual(
            change_product(OWNER, FIRST, self.product, self.archive, archive=True), 3
        )
        self.assertEqual(change_product(OWNER, FIRST, self.product, self.edit), 2)
        self.assertEqual(
            change_product(OWNER, FIRST, self.product, self.archive, archive=True), 3
        )
        self.assertEqual(create_product(OWNER, FIRST, self.original), self.product)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            row = Product.objects.get(pk=self.product)
            self.assertTrue(row.is_archived)
            self.assertEqual(
                (row.version, row.name_sw, row.sell_price_cents, row.barcode),
                (3, "Chai mpya", 3010, self.edit["barcode"]),
            )
            self.assertCountEqual(
                AuditEvent.objects.filter(subject_id=self.product).values_list(
                    "reason", flat=True
                ),
                ["CREATED", "EDITED", "ARCHIVED"],
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                ProductChange.objects.filter(product_id=self.product).delete()
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP):
            self.assertFalse(Product.objects.filter(pk=self.product).exists())
        with self.assertRaises(RequestConflict):
            change_product(
                OWNER,
                FIRST,
                self.product,
                {**self.edit, "version": "3", "request_id": str(uuid4())},
            )

    def test_stale_version_and_changed_payload(self) -> None:
        change_product(OWNER, FIRST, self.product, self.edit)
        for change in (
            {"request_id": str(uuid4())},
            {"name_en": "Other"},
            {"version": "2"},
        ):
            with self.assertRaises(RequestConflict):
                change_product(OWNER, FIRST, self.product, {**self.edit, **change})
        with self.assertRaises(RequestConflict):
            change_product(
                OWNER,
                FIRST,
                self.product,
                {"request_id": self.edit["request_id"], "version": "2"},
                archive=True,
            )
        with self.assertRaises(PermissionError):
            change_product(STAFF, FIRST, self.product, self.edit)
        with self.assertRaises(ShopNotVisible):
            change_product(OWNER, THIRD, self.product, self.edit)
        with self.assertRaises(ShopNotVisible):
            change_product(OWNER, FIRST, uuid4(), self.edit)

    def test_malformed_changes_and_duplicate_barcode_rollback(self) -> None:
        for v in ("", "0", "01", "-1", "1.0", "9007199254740991"):
            with self.assertRaises(ValueError):
                change_product(OWNER, FIRST, self.product, {**self.edit, "version": v})
        with self.assertRaises(ValueError):
            change_product(OWNER, FIRST, self.product, self.edit, archive=True)
        create_product(OWNER, FIRST, {**details(), "barcode": self.edit["barcode"]})
        with self.assertRaises(RequestConflict):
            change_product(OWNER, FIRST, self.product, self.edit)
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(Product.objects.get(pk=self.product).version, 1)
            self.assertFalse(
                ProductChange.objects.filter(product_id=self.product).exists()
            )
            self.assertEqual(
                AuditEvent.objects.filter(subject_id=self.product).count(), 1
            )

    def test_two_changes_based_on_same_version_only_one_wins(self) -> None:
        barrier = Barrier(2, timeout=10)

        def apply(name: str) -> int:
            try:
                barrier.wait()
                return change_product(
                    OWNER,
                    FIRST,
                    self.product,
                    {**self.edit, "name_en": name, "request_id": str(uuid4())},
                )
            except RequestConflict:
                return 0
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            results = list(pool.map(apply, ("Green", "Black")))
        self.assertCountEqual(results, [0, 2])
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(
                ProductChange.objects.filter(product_id=self.product).count(), 1
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    subject_id=self.product, reason="EDITED"
                ).count(),
                1,
            )

    def test_new_records_must_start_at_version_one(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            product = Product.objects.get(pk=self.product)
            product.id = uuid4()
            product.version = 5
            with self.assertRaises(ProgrammingError), transaction.atomic():
                product.save(force_insert=True)

    def test_scope_and_actor_enforced_even_for_direct_requests(self) -> None:
        with shop_scope(OWNER, FIRST, Action.VIEW_SHOP) as actor:
            owner_id = actor.pk
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as staff:
            staff_id = staff.pk
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            target = Product.objects.get(pk=self.product)
            for actor_id, shop_id in ((staff_id, FIRST), (owner_id, THIRD)):
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    ProductChange.objects.create(
                        actor_id=actor_id,
                        shop_id=shop_id,
                        product_id=target.pk,
                        base_version=1,
                        archive=False,
                        request_id=uuid4(),
                        name_en="Invalid",
                        name_sw="Bad",
                        unit="g",
                        barcode=None,
                        sell_price_cents=1,
                        reorder_level=target.reorder_level,
                    )
            self.assertEqual(Product.objects.get(pk=self.product).version, 1)

    def test_database_rejects_foreign_target_and_archive_with_edits(self) -> None:
        other = create_product(OWNER, THIRD, details())
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS) as owner:
            for target, version, archive in (
                (other, 1, False),
                (self.product, 1, True),
                (self.product, 2, False),
            ):
                with self.assertRaises(IntegrityError) as error, transaction.atomic():
                    ProductChange.objects.create(
                        actor=owner,
                        shop_id=FIRST,
                        product_id=target,
                        base_version=version,
                        archive=archive,
                        request_id=uuid4(),
                        name_en="Wrong",
                        name_sw="Bad",
                        unit="g",
                        barcode=None,
                        sell_price_cents=1,
                        reorder_level=Product.objects.get(
                            pk=self.product
                        ).reorder_level,
                    )
                self.assertEqual(
                    getattr(error.exception.__cause__, "sqlstate", None), "23514"
                )
            self.assertFalse(
                ProductChange.objects.filter(product_id=self.product).exists()
            )
            self.assertEqual(Product.objects.get(pk=self.product).version, 1)
        with shop_scope(OWNER, THIRD, Action.VIEW_SHOP):
            self.assertEqual(Product.objects.get(pk=other).version, 1)
