from __future__ import annotations

import uuid
from datetime import datetime
from decimal import Decimal

from django.db import models

from catalog.models import MAX_CENTS, MAX_QUANTITY, Product
from sales.models import ItemReturn, SaleLine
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


class StockReceipt(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    purchase_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    purchase: models.OneToOneField[Purchase, Purchase] = models.OneToOneField(
        Purchase, on_delete=models.PROTECT
    )
    received_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )


class StockReversal(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    original_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    original: models.OneToOneField[StockReceipt, StockReceipt] = models.OneToOneField(
        StockReceipt, on_delete=models.PROTECT
    )
    reversed_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )


class StockMovement(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop_id: uuid.UUID
    product_id: uuid.UUID
    receipt_id: uuid.UUID | None
    line_id: uuid.UUID | None
    reversal_id: uuid.UUID | None
    reverses_id: uuid.UUID | None
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    product: models.ForeignKey[Product, Product] = models.ForeignKey(
        Product, on_delete=models.PROTECT
    )
    receipt: models.ForeignKey[StockReceipt | None, StockReceipt | None] = (
        models.ForeignKey(StockReceipt, on_delete=models.PROTECT, null=True)
    )
    line: models.OneToOneField[PurchaseLine | None, PurchaseLine | None] = (
        models.OneToOneField(PurchaseLine, on_delete=models.PROTECT, null=True)
    )
    reversal: models.ForeignKey[StockReversal | None, StockReversal | None] = (
        models.ForeignKey(StockReversal, on_delete=models.PROTECT, null=True)
    )
    reverses: models.OneToOneField[StockMovement | None, StockMovement | None] = (
        models.OneToOneField(
            "self", on_delete=models.PROTECT, null=True, related_name="reversed_by"
        )
    )
    unit: models.CharField[str, str] = models.CharField(max_length=32)
    sequence: models.PositiveBigIntegerField[int, int] = (
        models.PositiveBigIntegerField()
    )
    before_quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    before_cents: models.BigIntegerField[int | None, int | None] = (
        models.BigIntegerField(null=True)
    )
    after_quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    after_cents: models.BigIntegerField[int | None, int | None] = (
        models.BigIntegerField(null=True)
    )
    shortfall: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    reconcile_cents: models.BigIntegerField[int | None, int | None] = (
        models.BigIntegerField(null=True)
    )
    item_return_id: uuid.UUID | None
    item_return: models.OneToOneField[ItemReturn | None, ItemReturn | None] = (
        models.OneToOneField(ItemReturn, null=True, on_delete=models.PROTECT)
    )

    sale_line_id: uuid.UUID | None
    sale_line: models.OneToOneField[SaleLine | None, SaleLine | None] = (
        models.OneToOneField(SaleLine, null=True, on_delete=models.PROTECT)
    )
    adjusted_by_id: uuid.UUID | None
    adjusted_by: models.ForeignKey[Membership | None, Membership | None] = (
        models.ForeignKey(Membership, null=True, on_delete=models.PROTECT)
    )
    adjusted_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(null=True)
    )
    reason: models.CharField[str | None, str | None] = models.CharField(
        max_length=8, null=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    item_return__isnull=True, reconcile_cents__isnull=False
                )
                & (
                    models.Q(sale_line__isnull=True)
                    & (
                        (
                            models.Q(
                                adjusted_by__isnull=True,
                                adjusted_at__isnull=True,
                                reason__isnull=True,
                            )
                            & (
                                models.Q(
                                    receipt__isnull=False,
                                    line__isnull=False,
                                    reversal__isnull=True,
                                    reverses__isnull=True,
                                )
                                | models.Q(
                                    receipt__isnull=True,
                                    line__isnull=True,
                                    reversal__isnull=False,
                                    reverses__isnull=False,
                                )
                            )
                        )
                        | models.Q(
                            receipt__isnull=True,
                            line__isnull=True,
                            reversal__isnull=True,
                            reverses__isnull=True,
                            adjusted_by__isnull=False,
                            adjusted_at__isnull=False,
                            reason__isnull=False,
                            reason__in=("damage", "theft", "expiry", "count"),
                            shortfall=0,
                            reconcile_cents=0,
                        )
                    )
                    | models.Q(
                        sale_line__isnull=False,
                        adjusted_by__isnull=True,
                        adjusted_at__isnull=True,
                        reason__isnull=True,
                        receipt__isnull=True,
                        line__isnull=True,
                        reversal__isnull=True,
                        reverses__isnull=True,
                        shortfall=0,
                        reconcile_cents=0,
                    )
                )
                | models.Q(
                    item_return__isnull=False,
                    sale_line__isnull=True,
                    adjusted_by__isnull=True,
                    adjusted_at__isnull=True,
                    reason__isnull=True,
                    receipt__isnull=True,
                    line__isnull=True,
                    reversal__isnull=True,
                    reverses__isnull=True,
                    after_quantity__gt=models.F("before_quantity"),
                ),
                name="movement_origin",
            ),
            models.UniqueConstraint(
                fields=("shop", "product", "sequence"), name="stock_sequence"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    sequence__gte=1,
                    before_quantity__range=(-MAX_QUANTITY, MAX_QUANTITY),
                    after_quantity__range=(-MAX_QUANTITY, MAX_QUANTITY),
                    before_cents__gte=0,
                    after_cents__gte=0,
                    shortfall__range=(Decimal(0), MAX_QUANTITY),
                    reconcile_cents__gte=0,
                ),
                name="stock_bounds",
            ),
        )


class DeliveryAssignment(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    recipient_id: uuid.UUID
    purchase_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT, related_name="+"
    )
    recipient: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    access_version: models.PositiveBigIntegerField[int, int] = (
        models.PositiveBigIntegerField()
    )
    purchase: models.OneToOneField[Purchase, Purchase] = models.OneToOneField(
        Purchase, on_delete=models.PROTECT
    )


class DeliveryItem(models.Model):
    """Only product and quantity information may cross the pricing boundary."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    assignment_id: uuid.UUID
    product_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    assignment: models.ForeignKey[DeliveryAssignment, DeliveryAssignment] = (
        models.ForeignKey(DeliveryAssignment, on_delete=models.PROTECT)
    )
    product: models.ForeignKey[Product, Product] = models.ForeignKey(
        Product, on_delete=models.PROTECT
    )
    unit: models.CharField[str, str] = models.CharField(max_length=32)
    quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("assignment", "product"), name="delivery_product"
            ),
        )


class DeliveryConfirmation(models.Model):
    """Immutable quantity-only attestation. The linked receipt uses the same UUID."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: uuid.UUID
    actor_id: uuid.UUID
    assignment_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    assignment: models.OneToOneField[DeliveryAssignment, DeliveryAssignment] = (
        models.OneToOneField(DeliveryAssignment, on_delete=models.PROTECT)
    )
    quantities: models.JSONField[dict[str, str], dict[str, str]] = models.JSONField()
