from __future__ import annotations

import uuid
from decimal import Decimal

from django.db import models

from shops.models import Shop

MAX_CENTS = 9_007_199_254_740_991
MAX_QUANTITY = Decimal("9007199254740.991")


class Product(models.Model):
    shop_id: uuid.UUID
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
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
    creation_digest: models.CharField[str | None, str | None] = models.CharField(
        max_length=64, null=True, editable=False
    )
    is_archived: models.BooleanField[bool, bool] = models.BooleanField(default=False)

    class Meta:
        constraints = (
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
