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
    action: models.CharField[str, str] = models.CharField(max_length=32)
    reason: models.CharField[str, str] = models.CharField(max_length=32)
    occurred_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(
                    action__in=tuple(a.name for a in Action), reason="ROLE_DENIED"
                )
                | models.Q(action="CREATE_SHOP", reason="CREATED"),
                name="audit_valid_action_reason",
            ),
        )
