from __future__ import annotations

import uuid

from django.db import models

from accounts.models import User


class Shop(models.Model):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    name: models.CharField[str, str] = models.CharField(max_length=120)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(name__regex=r"\S"), name="shops_nonempty_name"
            ),
        )


class Membership(models.Model):
    user_id: uuid.UUID
    shop_id: uuid.UUID

    class Role(models.TextChoices):
        OWNER = "owner"
        ATTENDANT = "attendant"

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    user: models.ForeignKey[User, User] = models.ForeignKey(
        User, on_delete=models.PROTECT
    )
    access_version: models.PositiveBigIntegerField[int, int] = (
        models.PositiveBigIntegerField(db_default=1, default=1)
    )
    role: models.CharField[str, str] = models.CharField(max_length=9, choices=Role)
    is_active: models.BooleanField[bool, bool] = models.BooleanField(default=True)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("shop", "user"), name="shops_one_membership"
            ),
            models.CheckConstraint(
                condition=models.Q(role__in=("owner", "attendant")),
                name="shops_known_role",
            ),
        )


class ShopCreation(models.Model):
    """Immutable original input for per-account request replay."""

    shop_id: uuid.UUID
    shop: models.OneToOneField[Shop, Shop] = models.OneToOneField(
        Shop, primary_key=True, on_delete=models.PROTECT
    )
    user: models.ForeignKey[User, User] = models.ForeignKey(
        User, on_delete=models.PROTECT
    )
    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    name: models.CharField[str, str] = models.CharField(max_length=120)

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("user", "request_id"), name="shops_creation_once"
            ),
            models.CheckConstraint(
                condition=models.Q(name__regex=r"\S"), name="shops_creation_name"
            ),
        )


class StaffChange(models.Model):
    """Immutable input and resulting membership ID for one owner request."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    shop: models.ForeignKey[Shop, Shop] = models.ForeignKey(
        Shop, on_delete=models.PROTECT
    )
    actor: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT, related_name="+"
    )
    request_id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField()
    user_id: uuid.UUID
    user: models.ForeignKey[User, User] = models.ForeignKey(
        User, on_delete=models.PROTECT
    )
    target_id: uuid.UUID
    target: models.ForeignKey[Membership, Membership] = models.ForeignKey(
        Membership, on_delete=models.PROTECT, related_name="+"
    )
    active: models.BooleanField[bool, bool] = models.BooleanField()

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=("actor", "request_id"), name="shops_staff_once"
            ),
        )
