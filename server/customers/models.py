from __future__ import annotations

import uuid

from django.db import models

from shops.models import Membership, Shop


class Customer(models.Model):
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
    label: models.CharField[str, str] = models.CharField(max_length=120)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(label__regex=r"\S"), name="customer_label_present"
            ),
        )
