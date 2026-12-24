"""Native OTP exchange and bearer lifecycle under Django CSRF protection."""

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from .android_tokens import (
    TOKEN_SHAPE,
    TokenPair,
    issue_tokens,
    revoke_access,
    rotate_refresh,
)
from .otp import allow_android_refresh
from .web import parse_auth_json, verify_otp_request


@sensitive_variables()
def _token_reply(pair: TokenPair) -> JsonResponse:
    return JsonResponse({"access": pair.access, "refresh": pair.refresh})


@sensitive_variables()
def _bearer(request: HttpRequest) -> str | HttpResponse:
    data = parse_auth_json(request, set())
    if isinstance(data, HttpResponse):
        return data
    scheme, _, token = request.headers.get("Authorization", "").partition(" ")
    if scheme.lower() != "bearer" or not TOKEN_SHAPE.fullmatch(token):
        return _invalid_bearer()
    return token


def _invalid_bearer() -> HttpResponse:
    return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})


@never_cache
@require_POST
@sensitive_variables()
def verify(request: HttpRequest) -> HttpResponse:
    user = verify_otp_request(request)
    if isinstance(user, HttpResponse):
        return user
    try:
        return _token_reply(issue_tokens(user))
    except ValueError:
        return HttpResponse(status=401)


@never_cache
@require_POST
@sensitive_variables()
def refresh(request: HttpRequest) -> HttpResponse:
    token = _bearer(request)
    if isinstance(token, HttpResponse):
        return token
    try:
        if not allow_android_refresh(request.META.get("REMOTE_ADDR", "")):
            return HttpResponse(status=429, headers={"Retry-After": "900"})
    except ValueError:
        return HttpResponse(status=400)
    pair = rotate_refresh(token)
    return _token_reply(pair) if pair is not None else _invalid_bearer()


@never_cache
@require_POST
@sensitive_variables()
def logout(request: HttpRequest) -> HttpResponse:
    token = _bearer(request)
    if isinstance(token, HttpResponse):
        return token
    if not revoke_access(token):
        return _invalid_bearer()
    return HttpResponse(status=204)
