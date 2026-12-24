"""A global identity. Shop roles are separate from the login key."""

from __future__ import annotations

import uuid
from datetime import datetime

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.contrib.auth.hashers import make_password
from django.contrib.postgres.fields import ArrayField
from django.db import models

from .phone import normalize_phone


def unusable_password() -> str:
    return make_password(None)


class UserManager(BaseUserManager["User"]):
    def create_user(self, phone_normalized: str) -> User:
        return self.create(phone_normalized=normalize_phone(phone_normalized))

    def get_by_natural_key(self, username: str | None) -> User:
        return super().get_by_natural_key(normalize_phone(username))

    async def aget_by_natural_key(self, username: str | None) -> User:
        return await super().aget_by_natural_key(normalize_phone(username))


class User(AbstractBaseUser):
    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    phone_normalized: models.CharField[str, str] = models.CharField(
        max_length=13, unique=True
    )
    password: models.CharField[str | int, str] = models.CharField(
        max_length=128, default=unusable_password, editable=False
    )
    is_active: models.BooleanField[bool, bool] = models.BooleanField(default=True)

    objects = UserManager()
    USERNAME_FIELD = "phone_normalized"

    def __str__(self) -> str:
        return str(self.pk)

    class Meta:
        constraints = (
            models.CheckConstraint(
                condition=models.Q(phone_normalized__regex=r"^\+254[17][0-9]{8}$"),
                name="accounts_canonical_mobile",
            ),
        )


class LoginChallenge(models.Model):
    """Only for login. The request UUID is also the idempotency key."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(primary_key=True)
    phone_key: models.CharField[str, str] = models.CharField(
        max_length=64, db_index=True
    )
    code_hash: models.CharField[str, str] = models.CharField(max_length=128)
    expires_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        db_index=True
    )
    attempts: ArrayField[list[uuid.UUID], list[uuid.UUID]] = ArrayField(
        models.UUIDField(), default=list
    )


class LoginBudget(models.Model):
    """Sliding windows shared by all workers. No raw phone numbers or IPs."""

    key: models.CharField[str, str] = models.CharField(primary_key=True, max_length=64)
    sends: ArrayField[list[datetime], list[datetime]] = ArrayField(
        models.DateTimeField(), default=list
    )
    checks: ArrayField[list[datetime], list[datetime]] = ArrayField(
        models.DateTimeField(), default=list
    )


class Device(models.Model):
    """A revocable login bound to an account. Shop access is evaluated separately."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    user: models.ForeignKey[User, User] = models.ForeignKey(
        User, on_delete=models.CASCADE, related_name="devices"
    )
    created_at: models.DateTimeField[datetime, datetime] = models.DateTimeField(
        auto_now_add=True
    )
    expires_at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    revoked_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(null=True, default=None)
    )


class AndroidGrant(models.Model):
    """One generation of an opaque access and refresh pair."""

    id: models.UUIDField[uuid.UUID, uuid.UUID] = models.UUIDField(
        primary_key=True, default=uuid.uuid4, editable=False
    )
    device: models.ForeignKey[Device, Device] = models.ForeignKey(
        Device, on_delete=models.CASCADE, related_name="android_grants"
    )
    access_digest: models.CharField[str, str] = models.CharField(
        max_length=64, unique=True
    )
    refresh_digest: models.CharField[str, str] = models.CharField(
        max_length=64, unique=True
    )
    access_expires_at: models.DateTimeField[datetime, datetime] = models.DateTimeField()
    rotated_at: models.DateTimeField[datetime | None, datetime | None] = (
        models.DateTimeField(null=True, default=None)
    )

    class Meta:
        constraints = (
            models.UniqueConstraint(
                fields=["device"],
                condition=models.Q(rotated_at__isnull=True),
                name="accounts_one_current_android_grant",
            ),
        )
