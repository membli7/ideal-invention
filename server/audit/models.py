from __future__ import annotations

import uuid
from datetime import datetime

from django.db import models

from shops.models import Membership, Shop
from shops.permissions import Action


class AuditEvent(models.Model):
    """Store identifiers and closed reason codes only, never request data."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop_id: uuid.UUID
    membership_id: uuid.UUID
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    membership: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT
    )
    subject_id: models.UUIDField[uuid.UUID | None, uuid.UUID | None] = models.UUIDField(
        null=True
    )
    action: models.CharField[str, str] = models.CharField(max_length=32)
    reason: models.CharField[str, str] = models.CharField(max_length=32)
    occurred_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    action__in=tuple(a.name for a in Action),
                    reason="ROLE_DENIED",
                    subject_id__isnull=True,
                )
                | models.Q(
                    action="CREATE_SHOP", reason="CREATED", subject_id__isnull=True
                )
                | models.Q(
                    action="MANAGE_PURCHASES",
                    reason="ASSIGNED",
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="MANAGE_PURCHASES",
                    reason="REVERSED",
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="MANAGE_LEDGER",
                    reason__in=("POSTED", "REVERSED"),
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="RECORD_SALE", reason="POSTED", subject_id__isnull=False
                )
                | models.Q(
                    action="ADJUST_STOCK",
                    reason__in=("DAMAGE", "THEFT", "EXPIRY", "COUNT"),
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="RECEIVE_STOCK",
                    reason="RECEIVED",
                    subject_id__isnull=False,
                )
                | models.Q(
                    action__in=(
                        "MANAGE_SUPPLIERS",
                        "MANAGE_PURCHASES",
                        "MANAGE_LEDGER",
                        "MANAGE_CREDIT",
                    ),
                    reason="CREATED",
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="MANAGE_PRODUCTS",
                    reason__in=("CREATED", "EDITED", "ARCHIVED"),
                    subject_id__isnull=False,
                )
                | models.Q(
                    action="MANAGE_STAFF",
                    reason__in=("GRANTED", "REVOKED"),
                    subject_id__isnull=False,
                ),
                name="audit_valid_action_reason",
            ),
        )


class DeviceRevocation(models.Model):
    """One account-level security event, never part of any shop's history."""

    device_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True
    )
    account_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    occurred_at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    reason: models.CharField[str, str] = models.CharField(max_length=32)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(reason="DEVICE_REVOKED"),
                name="audit_revocation_code",
            ),
        )
