"""Browser session binding and account-scoped device operations."""

from datetime import timedelta
from uuid import UUID

from django.contrib.auth import SESSION_KEY, login, logout
from django.db import transaction
from django.db.models import QuerySet
from django.http import HttpRequest
from django.utils.deprecation import MiddlewareMixin
from django.utils.timezone import now

from .models import Device, User

DEVICE_SESSION_KEY = "account_device_id"
BROWSER_LIFETIME = timedelta(days=1)


def _session_device_id(request: HttpRequest) -> UUID | None:
    raw = request.session.get(DEVICE_SESSION_KEY)
    if not isinstance(raw, str):
        return None
    try:
        return UUID(raw)
    except ValueError:
        return None


@transaction.atomic
def start_browser_session(request: HttpRequest, user: User) -> None:
    device = Device.objects.create(user=user, expires_at=now() + BROWSER_LIFETIME)
    request.session.flush()
    login(request, user)
    request.session[DEVICE_SESSION_KEY] = str(device.pk)
    request.session.set_expiry(device.expires_at)


def _active_devices(user: User) -> QuerySet[Device]:
    return Device.objects.filter(
        user=user, revoked_at__isnull=True, expires_at__gt=now()
    )


def list_browser_devices(request: HttpRequest, user: User) -> list[dict[str, object]]:
    current = _session_device_id(request)
    return [
        {
            "id": str(device.pk),
            "created_at": device.created_at,
            "current": device.pk == current,
        }
        for device in _active_devices(user).order_by("-created_at", "pk")
    ]


def _revoke_device(user: User, device_id: UUID) -> bool:
    owned = Device.objects.filter(user=user, pk=device_id)
    if owned.filter(revoked_at__isnull=True).update(revoked_at=now()):
        return True
    return owned.exists()


def end_browser_session(request: HttpRequest, user: User) -> None:
    device_id = _session_device_id(request)
    if device_id is not None:
        _revoke_device(user, device_id)
    logout(request)


def revoke_browser_device(request: HttpRequest, user: User, device_id: UUID) -> bool:
    if not _revoke_device(user, device_id):
        return False
    if _session_device_id(request) == device_id:
        logout(request)
    return True


class DeviceSessionMiddleware(MiddlewareMixin):
    def process_request(self, request: HttpRequest) -> None:
        if SESSION_KEY not in request.session:
            return
        device_id = _session_device_id(request)
        user = request.user
        if (
            device_id is None
            or not isinstance(user, User)
            or not _active_devices(user).filter(pk=device_id).exists()
        ):
            logout(request)
