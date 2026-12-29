from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models

from shops.models import Membership, Shop

MAX_CENTS = 9_007_199_254_740_991
MAX_QUANTITY = Decimal("9007199254740.991")


class ProductFields(models.Model):
    name_en: models.CharField[str, str] = models.CharField(max_length=120)
    name_sw: models.CharField[str, str] = models.CharField(max_length=120)
    unit: models.CharField[str, str] = models.CharField(max_length=32)
    barcode: models.CharField[str | None, str | None] = models.CharField(
        max_length=128, db_collation="C", null=True, blank=True
    )
    sell_price_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    reorder_level: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )

    class Meta:
        abstract = True


class Product(ProductFields):
    shop_id: uuid.UUID
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    version: models.PositiveBigIntegerField[int, int] = models.PositiveBigIntegerField(
        default=1
    )
    creation_digest: models.CharField[str | None, str | None] = models.CharField(
        max_length=64, null=True, editable=False
    )
    is_archived: models.BooleanField[bool, bool] = models.BooleanField(default=False)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("shop", "id", "unit"), name="catalog_stock_unit"
            ),
            models.UniqueConstraint(
                fields=("shop", "barcode"), name="catalog_shop_barcode"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    name_en__regex=r"\S", name_sw__regex=r"\S", unit__regex=r"\S"
                ),
                name="catalog_has_labels",
            ),
            models.CheckConstraint(
                condition=models.Q(barcode__isnull=True)
                | models.Q(barcode__regex=r"^[!-~]+$"),
                name="catalog_barcode_format",
            ),
            models.CheckConstraint(
                condition=models.Q(sell_price_cents__range=(1, MAX_CENTS)),
                name="catalog_price_bounds",
            ),
            models.CheckConstraint(
                condition=models.Q(reorder_level__range=(Decimal(0), MAX_QUANTITY)),
                name="catalog_reorder_bounds",
            ),
        )


class ProductChange(ProductFields):
    """One immutable request per actor, with the values at the time of the change."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    product_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    base_version: models.PositiveBigIntegerField[int, int] = (
        models.PositiveBigIntegerField()
    )
    archive: models.BooleanField[bool, bool] = models.BooleanField()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("actor", "request_id"), name="catalog_change_once"
            ),
            models.CheckConstraint(
                condition=models.Q(base_version__range=(1, 9007199254740990)),
                name="catalog_change_version",
            ),
        )


class ProductPhoto(models.Model):
    """Keep the retry receipt after a replacement retires the JPEG."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    product_id: uuid.UUID
    product: models.ForeignKey[Product, Product] = models.ForeignKey(
        Product, on_delete=models.PROTECT
    )
    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    base_version: models.PositiveBigIntegerField[int, int] = (
        models.PositiveBigIntegerField()
    )
    digest: models.CharField[str, str] = models.CharField(max_length=64)
    jpeg = models.BinaryField(null=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("actor", "request_id"), name="catalog_photo_once"
            ),
            models.CheckConstraint(
                condition=models.Q(base_version__range=(1, 9007199254740990)),
                name="catalog_photo_version",
            ),
        )
