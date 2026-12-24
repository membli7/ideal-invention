"""Opaque Android credentials issued after verified login."""

import re
from dataclasses import dataclass
from datetime import datetime, timedelta
from secrets import token_urlsafe

from django.db import transaction
from django.utils.crypto import salted_hmac
from django.utils.timezone import now
from django.views.decorators.debug import sensitive_variables

from .models import AndroidGrant, Device, User

ACCESS_LIFETIME = timedelta(minutes=5)
DEVICE_LIFETIME = timedelta(days=30)
TOKEN_SHAPE = re.compile("[A-Za-z0-9_-]{43}")


@dataclass(frozen=True, repr=False)
class TokenPair:
    access: str
    refresh: str


@sensitive_variables()
def _digest(kind: str, token: str) -> str:
    return salted_hmac(
        f"accounts.android.{kind}", token, algorithm="sha256"
    ).hexdigest()


@sensitive_variables()
def _new_pair(device: Device, issued_at: datetime) -> TokenPair:
    access, refresh = token_urlsafe(32), token_urlsafe(32)
    AndroidGrant.objects.create(
        device=device,
        access_digest=_digest("access", access),
        refresh_digest=_digest("refresh", refresh),
        access_expires_at=min(device.expires_at, issued_at + ACCESS_LIFETIME),
    )
    return TokenPair(access=access, refresh=refresh)


@sensitive_variables()
@transaction.atomic
def issue_tokens(user: User) -> TokenPair:
    """Accept only the user returned by the verified OTP flow."""
    if not User.objects.filter(pk=user.pk, is_active=True).exists():
        raise ValueError
    issued_at = now()
    device = Device.objects.create(user=user, expires_at=issued_at + DEVICE_LIFETIME)
    return _new_pair(device, issued_at)


@sensitive_variables()
def _active_grant(token: object) -> AndroidGrant | None:
    if not isinstance(token, str) or not TOKEN_SHAPE.fullmatch(token):
        return None
    checked_at = now()
    return (
        AndroidGrant.objects.select_related("device__user")
        .filter(
            access_digest=_digest("access", token),
            access_expires_at__gt=checked_at,
            rotated_at__isnull=True,
            device__revoked_at__isnull=True,
            device__expires_at__gt=checked_at,
            device__user__is_active=True,
        )
        .first()
    )


@sensitive_variables()
def authenticate_access(token: object) -> User | None:
    grant = _active_grant(token)
    return grant.device.user if grant is not None else None


@sensitive_variables()
def revoke_access(token: object) -> bool:
    grant = _active_grant(token)
    if grant is None:
        return False
    return bool(
        Device.objects.filter(pk=grant.device.pk, revoked_at__isnull=True).update(
            revoked_at=now()
        )
    )


@sensitive_variables()
@transaction.atomic
def rotate_refresh(token: object) -> TokenPair | None:
    if not isinstance(token, str) or not TOKEN_SHAPE.fullmatch(token):
        return None
    grant = (
        AndroidGrant.objects.select_related("device")
        .filter(refresh_digest=_digest("refresh", token))
        .first()
    )
    if grant is None:
        return None
    device = (
        Device.objects.select_related("user")
        .select_for_update(of=("self",))
        .filter(pk=grant.device.pk)
        .first()
    )
    issued_at = now()
    if (
        device is None
        or device.revoked_at is not None
        or device.expires_at <= issued_at
        or not device.user.is_active
    ):
        return None
    if not AndroidGrant.objects.filter(pk=grant.pk, rotated_at__isnull=True).update(
        rotated_at=issued_at
    ):
        device.revoked_at = issued_at
        device.save(update_fields=["revoked_at"])
        return None
    return _new_pair(device, issued_at)
