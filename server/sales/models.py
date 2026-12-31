from __future__ import annotations

from datetime import datetime
from uuid import UUID

from django.db import models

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
                    mpesa_cents=models.F("unitemised_cents") - models.F("cash_cents"),
                ),
                name="sale_exact_amount",
            ),
        )
