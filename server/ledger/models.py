from __future__ import annotations

from datetime import datetime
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


class JournalRecord(models.Model):
    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, editable=False
    )
    shop_id: UUID
    actor_id: UUID
    previous_id: UUID | None
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    previous: models.OneToOneField[JournalRecord | None, JournalRecord | None] = (
        models.OneToOneField(
            "self", null=True, on_delete=models.PROTECT, related_name="successor"
        )
    )
    source_id: models.UUIDField[UUID, UUID] = models.UUIDField(editable=False)
    event: models.CharField[str, str] = models.CharField(max_length=32)
    line_count: models.PositiveSmallIntegerField[int, int] = (
        models.PositiveSmallIntegerField()
    )
    posted_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("shop", "source_id"),
                condition=models.Q(previous__isnull=True, event="opening"),
                name="ledger_one_opening",
            ),
            models.CheckConstraint(
                condition=models.Q(line_count=2)
                & (
                    models.Q(event="opening")
                    | models.Q(event="reversal", previous__isnull=False)
                )
                | models.Q(
                    event="sale",
                    previous__isnull=True,
                    source_id=models.F("id"),
                    line_count__in=(2, 3, 4, 5, 6),
                )
                | models.Q(
                    event="return",
                    previous__isnull=True,
                    source_id=models.F("id"),
                    line_count__in=(2, 3, 4, 5, 6),
                ),
                name="ledger_journal_shape",
            ),
        )


class LedgerEntry(models.Model):
    id: models.UUIDField[UUID, UUID] = models.UUIDField(
        primary_key=True, default=uuid4, editable=False
    )
    shop_id: UUID
    account_id: UUID
    journal_id: UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    account: models.ForeignKey[Account, Account] = models.ForeignKey(
        Account, on_delete=models.PROTECT
    )
    journal: models.ForeignKey[JournalRecord, JournalRecord] = models.ForeignKey(
        JournalRecord, on_delete=models.PROTECT
    )
    position: models.PositiveSmallIntegerField[int, int] = (
        models.PositiveSmallIntegerField()
    )
    debit_cents: models.BigIntegerField[int, int] = models.BigIntegerField(default=0)
    credit_cents: models.BigIntegerField[int, int] = models.BigIntegerField(default=0)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("journal", "position"), name="ledger_line_position"
            ),
            models.CheckConstraint(
                condition=models.Q(debit_cents__gt=0, credit_cents=0)
                | models.Q(debit_cents=0, credit_cents__gt=0),
                name="ledger_one_side",
            ),
        )
