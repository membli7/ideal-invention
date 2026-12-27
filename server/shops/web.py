from collections.abc import Callable
from uuid import UUID

from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET, require_http_methods

from accounts.android_tokens import authenticate_access
from accounts.models import User
from accounts.web import parse_auth_json
from audit.history import history

from .changes import change_staff
from .creation import RequestConflict, create_shop
from .listing import list_shops
from .scope import ShopNotVisible
from .staff import list_staff


@sensitive_variables()
def _principal(request: HttpRequest) -> User | None:
    authorization = request.headers.get("Authorization")
    if authorization is None:
        return request.user if isinstance(request.user, User) else None
    if settings.SESSION_COOKIE_NAME in request.COOKIES:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return None
    return authenticate_access(token)


@never_cache
@require_http_methods(["GET", "POST"])
def shops(request: HttpRequest) -> HttpResponse:
    user = _principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if request.method == "POST":
        return _create(request, user)
    return _list(request, lambda cursor: list_shops(user, cursor))


@never_cache
@require_GET
def audit_history(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = _principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    return _list(request, lambda cursor: history(user, shop_id, cursor))


@never_cache
@require_http_methods(["GET", "POST"])
def memberships(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = _principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if request.method == "POST":
        return _staff_change(request, user, shop_id)
    return _list(request, lambda cursor: list_staff(user, shop_id, cursor))


def _list(
    request: HttpRequest, page: Callable[[str | None], dict[str, object]]
) -> HttpResponse:
    if (
        request.read(1)
        or request.GET.keys() - {"cursor"}
        or len(request.GET.getlist("cursor")) > 1
    ):
        return HttpResponse(status=400)
    try:
        cursor = request.GET.get("cursor")
        return JsonResponse(page(cursor))
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except ValueError:
        return HttpResponse(status=400)


def _create(request: HttpRequest, user: User) -> HttpResponse:
    data = parse_auth_json(request, {"name", "request_id"})
    if isinstance(data, HttpResponse):
        return data
    try:
        shop_id = create_shop(user, UUID(data["request_id"]), data["name"])
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
    return JsonResponse({"id": str(shop_id), "version": 1}, status=201)


def _staff_change(request: HttpRequest, user: User, shop_id: UUID) -> HttpResponse:
    data = parse_auth_json(request, {"user_id", "operation", "request_id"})
    if isinstance(data, HttpResponse):
        return data
    if data["operation"] not in ("grant", "revoke"):
        return HttpResponse(status=400)
    try:
        account_id = UUID(data["user_id"])
        if account_id.version != 4 or str(account_id) != data["user_id"]:
            return HttpResponse(status=400)
        membership_id = change_staff(
            user,
            shop_id,
            UUID(data["request_id"]),
            account_id,
            data["operation"] == "grant",
        )
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
    return JsonResponse({"id": str(membership_id)})
