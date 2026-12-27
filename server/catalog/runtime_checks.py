"""Product constraints and row access using the restricted shop_app login."""

from collections.abc import Iterator
from contextlib import contextmanager
from decimal import Decimal
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, transaction
from psycopg.errors import InsufficientPrivilege

from audit.models import AuditEvent
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF, THIRD
from shops.scope import shop_scope

from .models import Product


def item(shop: UUID = FIRST, barcode: str | None = None) -> Product:
    return Product(
        id=uuid4(),
        shop_id=shop,
        name_en="Milk",
        name_sw="Maziwa",
        unit="L",
        barcode=barcode,
        sell_price_cents=5050,
        reorder_level=Decimal("1.025"),
    )


class CatalogTests(TestCase):
    @contextmanager
    def denied(self) -> Iterator[None]:
        with self.assertRaises(ProgrammingError) as error, transaction.atomic():
            yield
        self.assertIsInstance(error.exception.__cause__, InsufficientPrivilege)

    def test_owner_insert_and_active_attendant_reads_are_scoped(self) -> None:
        product = item()
        archived = item()
        archived.is_archived = True
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            product.save(force_insert=True)
            archived.save(force_insert=True)
            self.assertTrue(Product.objects.filter(pk=archived.pk).exists())
            with self.denied():
                item(THIRD).save(force_insert=True)
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE):
            saved = Product.objects.get(pk=product.pk)
            self.assertEqual(saved.reorder_level, Decimal("1.025"))
            self.assertFalse(Product.objects.filter(pk=archived.pk).exists())
            with self.denied():
                item().save(force_insert=True)
        with shop_scope(OWNER, THIRD, Action.VIEW_SHOP):
            self.assertFalse(Product.objects.filter(pk=product.pk).exists())
        self.assertFalse(Product.objects.exists())
        with self.denied():
            item().save(force_insert=True)

    def test_staff_denial_recorded_once(self) -> None:
        with shop_scope(STAFF, FIRST, Action.VIEW_SHOP) as member:
            actor = member.pk
        events = AuditEvent.objects.filter(
            shop_id=FIRST,
            membership_id=actor,
            action="MANAGE_PRODUCTS",
            reason="ROLE_DENIED",
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            before = events.count()
        with (
            self.assertRaises(PermissionError),
            shop_scope(STAFF, FIRST, Action.MANAGE_PRODUCTS),
        ):
            self.fail("Unexpected catalog access")
        with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
            self.assertEqual(events.count(), before + 1)

    def test_no_update_or_delete_grant(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            product = item()
            product.save(force_insert=True)
            with self.denied():
                Product.objects.filter(pk=product.pk).update(name_sw="Other")
            with self.denied():
                Product.objects.filter(pk=product.pk).delete()

    def test_barcode_unique_including_archives_only_inside_shop(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            product = item(FIRST, "00123")
            product.is_archived = True
            product.save(force_insert=True)
            with self.assertRaises(IntegrityError), transaction.atomic():
                item(FIRST, "00123").save(force_insert=True)
            for code in (None, None, "123"):
                item(FIRST, code).save(force_insert=True)
        with shop_scope(OWNER, THIRD, Action.MANAGE_PRODUCTS):
            item(THIRD, "00123").save(force_insert=True)
            self.assertEqual(Product.objects.get(barcode="00123").shop_id, THIRD)

    def test_price_and_reorder_bounds(self) -> None:
        limit = 9007199254740991
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            for cents in (0, -1, limit + 1):
                product = item()
                product.sell_price_cents = cents
                with (
                    self.subTest(cents=cents),
                    self.assertRaises(IntegrityError),
                    transaction.atomic(),
                ):
                    product.save(force_insert=True)
            for qty in ("-0.001", "9007199254740.992"):
                product = item()
                product.reorder_level = Decimal(qty)
                with (
                    self.subTest(qty=qty),
                    self.assertRaises(IntegrityError),
                    transaction.atomic(),
                ):
                    product.save(force_insert=True)
            product = item()
            product.sell_price_cents = limit
            product.reorder_level = Decimal("9007199254740.991")
            product.save(force_insert=True)

    def test_blank_fields_and_bad_barcodes_rejected(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            for field in ("name_en", "name_sw", "unit", "barcode"):
                product = item()
                setattr(product, field, "  ")
                with (
                    self.subTest(field=field),
                    self.assertRaises(IntegrityError),
                    transaction.atomic(),
                ):
                    product.save(force_insert=True)
            for code in ("", "a b", "a\nb", "é"):
                with (
                    self.subTest(code=code),
                    self.assertRaises(IntegrityError),
                    transaction.atomic(),
                ):
                    item(FIRST, code).save(force_insert=True)
