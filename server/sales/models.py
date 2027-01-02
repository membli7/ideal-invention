from __future__ import annotations

from datetime import datetime
from decimal import Decimal
from uuid import UUID

from django.db import models

from catalog.models import Product
from customers.models import Customer, DebtEntry
from shops.models import Membership, Shop


class AmountSaleRecord(models.Model):
    """An unitemised receipt has no cost basis or stock movement."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: UUID
    actor_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    unitemised_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    cash_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    mpesa_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    credit_cents: models.BigIntegerField[int, int] = models.BigIntegerField(default=0)
    customer_id: UUID | None
    customer: models.ForeignKey[Customer | None, Customer | None] = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    @property
    def cost_cents(self) -> None:
        return None

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    unitemised_cents__gt=0,
                    cash_cents__gte=0,
                    mpesa_cents__gte=0,
                    credit_cents=models.F("unitemised_cents")
                    - models.F("cash_cents")
                    - models.F("mpesa_cents"),
                )
                & (
                    models.Q(credit_cents=0, customer__isnull=True)
                    | models.Q(credit_cents__gt=0, customer__isnull=False)
                ),
                name="sale_exact_amount",
            ),
        )


class Sale(models.Model):
    """Canonical request and tender only. Costs live on private lines."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: UUID
    actor_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )

    items: models.JSONField[list[dict[str, str]], list[dict[str, str]]] = (
        models.JSONField()
    )
    # Older sales have no original product labels. Never guess from today's catalog.
    receipt_lines: models.JSONField[
        list[dict[str, str]] | None, list[dict[str, str]] | None
    ] = models.JSONField(null=True)
    cash_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    mpesa_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    credit_cents: models.BigIntegerField[int, int] = models.BigIntegerField(default=0)
    customer_id: UUID | None
    customer: models.ForeignKey[Customer | None, Customer | None] = models.ForeignKey(
        Customer, on_delete=models.PROTECT, null=True
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(cash_cents__gte=0, mpesa_cents__gte=0)
                & (
                    (
                        models.Q(credit_cents=0, customer__isnull=True)
                        & (models.Q(cash_cents__gt=0) | models.Q(mpesa_cents__gt=0))
                    )
                    | models.Q(credit_cents__gt=0, customer__isnull=False)
                ),
                name="sale_positive_tender",
            ),
        )


class SaleLine(models.Model):
    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    sale_id: UUID
    shop_id: UUID
    product_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    sale: models.ForeignKey[Sale, Sale] = models.ForeignKey(
        Sale, on_delete=models.PROTECT
    )
    product: models.ForeignKey[Product, Product] = models.ForeignKey(
        Product, on_delete=models.PROTECT
    )
    unit: models.CharField[str, str] = models.CharField(max_length=32)
    quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    unit_price_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    discount_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    revenue_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    cost_cents: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(
        null=True
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("sale", "product"), name="one_line_per_sold_product"
            ),
            models.CheckConstraint(
                condition=models.Q(
                    quantity__gt=0,
                    unit_price_cents__gt=0,
                    discount_cents__gte=0,
                    revenue_cents__gte=0,
                    cost_cents__gte=0,
                ),
                name="sale_line_bounds",
            ),
        )


class ItemReturn(models.Model):
    """Accepted quantity against an immutable sale line. Only resalable goods go back into stock."""

    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: UUID
    actor_id: UUID
    line_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    line: models.ForeignKey[SaleLine, SaleLine] = models.ForeignKey(
        SaleLine, on_delete=models.PROTECT
    )
    # A credit return is also the immutable reduction against its sale's debt.
    # Keep the link even if previous returns already cleared that debt.
    # Leave DELETE to PostgreSQL. Its FK and grants apply even on empty queries.
    debt_id: UUID | None
    debt: models.ForeignKey[DebtEntry | None, DebtEntry | None] = models.ForeignKey(
        DebtEntry, null=True, on_delete=models.DO_NOTHING
    )
    debt_cents: models.BigIntegerField[int, int] = models.BigIntegerField(default=0)
    resalable: models.BooleanField[bool, bool] = models.BooleanField(default=False)
    # Set by the database only for resalable goods, after locking the receipt.
    returned_before: models.DecimalField[Decimal | None, Decimal | None] = (
        models.DecimalField(max_digits=16, decimal_places=3, null=True)
    )
    quantity: models.DecimalField[Decimal, Decimal] = models.DecimalField(
        max_digits=16, decimal_places=3
    )
    cash_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    mpesa_cents: models.BigIntegerField[int, int] = models.BigIntegerField()
    cost_cents: models.BigIntegerField[int | None, int | None] = models.BigIntegerField(
        null=True
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(debt_cents=0)
                | models.Q(debt__isnull=False, debt_cents__gt=0),
                name="return_debt_link",
            ),
            models.CheckConstraint(
                condition=models.Q(
                    quantity__gt=0,
                    cash_cents__gte=0,
                    mpesa_cents__gte=0,
                    cost_cents__gte=0,
                ),
                name="return_bounds",
            ),
        )
