"""Same-origin browser authentication. Only accept small flat JSON objects."""

import json
from uuid import UUID

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_POST

from .devices import (
    end_browser_session,
    list_browser_devices,
    revoke_browser_device,
    start_browser_session,
)
from .models import User
from .otp import request_login, verify_login

MAX_BYTES = 1024


def _unique_strings(pairs: list[tuple[str, object]]) -> dict[str, str]:
    data: dict[str, str] = {}
    for key, value in pairs:
        if key in data or not isinstance(value, str):
            raise ValueError
        data[key] = value
    return data


@sensitive_variables()
def parse_auth_json(
    request: HttpRequest, fields: set[str]
) -> dict[str, str] | HttpResponse:
    if request.GET:
        return HttpResponse(status=400)
    if request.content_type != "application/json":
        return HttpResponse(status=415)
    body = request.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        return HttpResponse(status=413)
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_strings)
        if not isinstance(data, dict) or data.keys() != fields:
            raise ValueError
        for name in fields.intersection({"request_id", "attempt_id"}):
            key = UUID(data[name])
            if key.version != 4 or str(key) != data[name]:
                raise ValueError
        return data
    except (ValueError, RecursionError):
        return HttpResponse(status=400)


@never_cache
@require_GET
@ensure_csrf_cookie
def csrf_cookie(request: HttpRequest) -> HttpResponse:
    return HttpResponse(status=204 if not request.GET else 400)


@never_cache
@require_POST
@sensitive_variables()
def otp_request(request: HttpRequest) -> HttpResponse:
    if request.user.is_authenticated:
        return HttpResponse(status=403)
    if settings.LOGIN_SMS_PROVIDER is None:
        return HttpResponse(status=503)
    data = parse_auth_json(request, {"phone", "request_id"})
    if isinstance(data, HttpResponse):
        return data
    try:
        request_login(
            data["phone"],
            request.META.get("REMOTE_ADDR", ""),
            UUID(data["request_id"]),
            settings.LOGIN_SMS_PROVIDER,
        )
    except ValueError:
        return HttpResponse(status=400)
    return HttpResponse(status=202)


@sensitive_variables()
def verify_otp_request(request: HttpRequest) -> User | HttpResponse:
    if request.user.is_authenticated:
        return HttpResponse(status=403)
    if settings.LOGIN_SMS_PROVIDER is None:
        return HttpResponse(status=503)
    data = parse_auth_json(request, {"phone", "request_id", "attempt_id", "code"})
    if isinstance(data, HttpResponse):
        return data
    try:
        user = verify_login(
            data["phone"],
            request.META.get("REMOTE_ADDR", ""),
            UUID(data["request_id"]),
            UUID(data["attempt_id"]),
            data["code"],
        )
    except ValueError:
        return HttpResponse(status=400)
    if user is None:
        return HttpResponse(status=401)
    return user


@never_cache
@require_POST
@sensitive_variables()
def otp_verify(request: HttpRequest) -> HttpResponse:
    user = verify_otp_request(request)
    if isinstance(user, HttpResponse):
        return user
    start_browser_session(request, user)
    return HttpResponse(status=204)


@never_cache
@require_POST
def sign_out(request: HttpRequest) -> HttpResponse:
    user = request.user
    if not isinstance(user, User):
        return HttpResponse(status=401)
    data = parse_auth_json(request, set())
    if isinstance(data, HttpResponse):
        return data
    end_browser_session(request, user)
    return HttpResponse(status=204)


@never_cache
@require_GET
def own_devices(request: HttpRequest) -> HttpResponse:
    user = request.user
    if not isinstance(user, User):
        return HttpResponse(status=401)
    if request.GET:
        return HttpResponse(status=400)
    return JsonResponse({"devices": list_browser_devices(request, user)})


@never_cache
@require_POST
def revoke_own_device(request: HttpRequest, device_id: UUID) -> HttpResponse:
    user = request.user
    if not isinstance(user, User):
        return HttpResponse(status=401)
    data = parse_auth_json(request, set())
    if isinstance(data, HttpResponse):
        return data
    if not revoke_browser_device(request, user, device_id):
        return HttpResponse(status=404)
    return HttpResponse(status=204)
