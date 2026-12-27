"""Single-use phone login. Always lock the IP, then phone, then challenge."""

import re
from datetime import datetime, timedelta
from ipaddress import IPv6Address, ip_address
from string import digits
from uuid import UUID

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.utils.crypto import get_random_string, salted_hmac
from django.utils.timezone import now
from django.views.decorators.debug import sensitive_variables

from .models import LoginBudget, LoginChallenge, User
from .phone import normalize_phone
from .sms import SmsDeliveryError, SmsProvider

WINDOW = timedelta(minutes=15)
LIFETIME = timedelta(minutes=5)
PHONE_SENDS = 3
PHONE_CHECKS = 5
IP_SENDS = 10
IP_CHECKS = 20


def _validate_ids(*keys: UUID) -> None:
    if any(not isinstance(key, UUID) or key.version != 4 for key in keys):
        raise ValueError


def _key(kind: str, value: str) -> str:
    return salted_hmac(f"accounts.login.{kind}", value, algorithm="sha256").hexdigest()


def _peer(value: str) -> str:
    if not isinstance(value, str) or len(value) > 45 or "%" in value:
        raise ValueError
    try:
        address = ip_address(value)
    except ValueError:
        raise ValueError from None
    if isinstance(address, IPv6Address) and address.ipv4_mapped:
        address = address.ipv4_mapped
    return _key("ip", str(address))


def _budget(key: str) -> LoginBudget:
    row, _ = LoginBudget.objects.select_for_update().get_or_create(key=key)
    cutoff = now() - WINDOW
    row.sends = [stamp for stamp in row.sends if stamp > cutoff]
    row.checks = [stamp for stamp in row.checks if stamp > cutoff]
    return row


def _record(row: LoginBudget, times: list[datetime]) -> None:
    times.append(now())
    row.save(update_fields=["sends", "checks"])


@sensitive_variables()
def _deliver(provider: SmsProvider, phone: str, code: str, key: UUID) -> None:
    try:
        provider.send(phone, code)
    except SmsDeliveryError:
        LoginChallenge.objects.filter(pk=key).update(code_hash="")


@sensitive_variables()
@transaction.atomic
def request_login(phone: str, ip: str, request_id: UUID, provider: SmsProvider) -> None:
    """Do not inspect account existence, or expose throttling to the caller."""
    phone = normalize_phone(phone)
    _validate_ids(request_id)
    peer_key = _peer(ip)
    if LoginChallenge.objects.filter(pk=request_id).exists():
        return
    peer = _budget(peer_key)
    if len(peer.sends) >= IP_SENDS:
        return
    mobile = _budget(_key("phone", phone))
    if len(mobile.sends) >= PHONE_SENDS or len(mobile.checks) >= PHONE_CHECKS:
        return
    code = get_random_string(6, allowed_chars=digits)
    _, created = LoginChallenge.objects.get_or_create(
        pk=request_id,
        defaults={
            "phone_key": mobile.key,
            "code_hash": make_password(code),
            "expires_at": now() + LIFETIME,
        },
    )
    if not created:
        return
    LoginChallenge.objects.filter(phone_key=mobile.key).exclude(pk=request_id).exclude(
        code_hash=""
    ).update(code_hash="")
    _record(peer, peer.sends)
    _record(mobile, mobile.sends)
    transaction.on_commit(lambda: _deliver(provider, phone, code, request_id))


@sensitive_variables()
@transaction.atomic
def verify_login(
    phone: str, ip: str, request_id: UUID, attempt_id: UUID, code: str
) -> User | None:
    """Issue at most one proof of identity, even on simultaneous attempts."""
    phone = normalize_phone(phone)
    _validate_ids(request_id, attempt_id)
    if not isinstance(code, str) or not re.fullmatch("[0-9]{6}", code):
        return None
    peer = _budget(_peer(ip))
    if len(peer.checks) >= IP_CHECKS:
        return None
    phone_key = _key("phone", phone)
    scoped = LoginChallenge.objects.filter(pk=request_id, phone_key=phone_key)
    if not scoped.exists():
        _record(peer, peer.checks)
        return None
    mobile = _budget(phone_key)
    challenge = scoped.select_for_update().first()
    if challenge is None or attempt_id in challenge.attempts:
        return None
    if not challenge.code_hash or len(mobile.checks) >= PHONE_CHECKS:
        return None
    _record(peer, peer.checks)
    challenge.attempts.append(attempt_id)
    valid = challenge.expires_at > now() and check_password(code, challenge.code_hash)
    if not valid:
        _record(mobile, mobile.checks)
    if valid or challenge.expires_at <= now() or len(mobile.checks) >= PHONE_CHECKS:
        challenge.code_hash = ""
    challenge.save(update_fields=["code_hash", "attempts"])
    if not valid or challenge.expires_at <= now():
        return None
    user, _ = User.objects.get_or_create(phone_normalized=phone)
    return user if user.is_active else None


@transaction.atomic
def allow_android_refresh(ip: str) -> bool:
    """Reserve one refresh attempt in a shared, separate peer budget."""
    row = _budget(_key("android_refresh", _peer(ip)))
    if len(row.checks) >= IP_CHECKS:
        return False
    _record(row, row.checks)
    return True


CATALOG_UPLOADS = 20


@transaction.atomic
def allow_catalog_upload(user_id: UUID) -> bool:
    """Use one separate rolling account budget across shops and devices."""
    row = _budget(_key("catalog_upload", str(user_id)))
    if len(row.checks) >= CATALOG_UPLOADS:
        return False
    _record(row, row.checks)
    return True
