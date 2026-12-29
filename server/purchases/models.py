from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from django.db import models

from catalog.models import MAX_CENTS, MAX_QUANTITY, Product
from shops.models import Membership, Shop


class Supplier(models.Model):
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    name: models.CharField[str, str] = models.CharField(max_length=120)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(name__regex=r"\S"), name="supplier_name_present"
            ),
        )


MAX_LINES = 100


class Purchase(models.Model):
    """Immutable owner-priced order. Only receipt changes stock."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    supplier_id: uuid.UUID | None
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    supplier: models.ForeignKey[Supplier | None, Supplier | None] = models.ForeignKey(
        Supplier, on_delete=models.PROTECT, null=True
    )
    line_count: models.PositiveSmallIntegerField[int, int] = (
        models.PositiveSmallIntegerField()
    )
    total_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    line_count__range=(1, MAX_LINES),
                    total_cents__range=(0, MAX_LINES * MAX_CENTS),
                ),
                name="purchase_bounds",
            ),
        )


class PurchaseLine(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop_id: uuid.UUID
    purchase_id: uuid.UUID
    product_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    purchase: models.ForeignKey[Purchase, Purchase] = models.ForeignKey(
        Purchase, on_delete=models.PROTECT
    )
    product: models.ForeignKey[Product, Product] = models.ForeignKey(
        Product, on_delete=models.PROTECT
    )
    position: models.PositiveSmallIntegerField[int, int] = (
        models.PositiveSmallIntegerField()
    )
    unit: models.CharField[str, str] = models.CharField(max_length=32)
    quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    cost_cents: models.BigIntegerField[int, int] = models.BigIntegerField()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("purchase", "position"), name="purchase_position"
            ),
            models.UniqueConstraint(
                fields=("purchase", "product"), name="purchase_product"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    position__range=(1, MAX_LINES),
                    quantity__range=(Decimal("0.001"), MAX_QUANTITY),
                    cost_cents__range=(0, MAX_CENTS),
                ),
                name="purchase_line_bounds",
            ),
        )
