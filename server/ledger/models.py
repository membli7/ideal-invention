from __future__ import annotations

from uuid import UUID, uuid4

from django.db import models

from shops.models import Membership, Shop


class Kind(models.TextChoices):
    CASH = "cash"
    MPESA = "mpesa"
    BANK = "bank"
    AGENT_FLOAT = "agent_float"
    INVENTORY = "inventory"
    RECEIVABLE = "receivable"
    COMMISSION_RECEIVABLE = "commission_receivable"
    SUPPLIER_PAYABLE = "supplier_payable"
    CAPITAL = "capital"
    DRAWINGS = "drawings"
    SALES = "sales"
    SALES_RETURNS = "sales_returns"
    COMMISSION_INCOME = "commission_income"
    COGS = "cogs"
    OPERATING_EXPENSE = "operating_expense"
    STOCK_LOSS = "stock_loss"


class Account(models.Model):
    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    shop_id: UUID
    actor_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    kind: models.CharField[str, str] = models.CharField(max_length=32, choices=Kind)

    class Meta:
        constraints = (
            models.UniqueConstraint(fields=("shop", "kind"), name="ledger_shop_kind"),
            models.CheckConstraint(
                condition=models.Q(kind__in=Kind.values), name="ledger_known_kind"
            ),
        )
