"""Opening balance endpoints. Monetary amounts cross the wire as strings."""

import re
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods, require_POST

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .models import Kind
from .openings import current_openings
from .posting import open_balance, reverse_opening


def _reference(raw: str) -> UUID:
    value = UUID(raw)
    if value.version != 4 or str(value) != raw:
        raise ValueError
    return value


@never_cache
@require_http_methods(["GET", "POST"])
def openings(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    return _handle(request, shop_id, reverse=False)


@never_cache
@require_POST
def reversals(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    return _handle(request, shop_id, reverse=True)


@sensitive_variables()
def _handle(request: HttpRequest, shop_id: UUID, *, reverse: bool) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    try:
        if request.method == "GET":
            if request.GET or request.read(1):
                return HttpResponse(status=400)
            return JsonResponse(current_openings(user, shop_id))
        fields = (
            {"request_id", "opening_id"}
            if reverse
            else {"request_id", "kind", "cents", "after_reversal"}
        )
        data = parse_fields(request, fields, max_bytes=2048)
        if isinstance(data, HttpResponse):
            return data
        key = UUID(data["request_id"])
        if reverse:
            result = reverse_opening(user, shop_id, key, _reference(data["opening_id"]))
        else:
            if not re.fullmatch(r"-?[1-9][0-9]{0,18}", data["cents"]):
                raise ValueError
            prior = data["after_reversal"]
            result = open_balance(
                user,
                shop_id,
                key,
                Kind(data["kind"]),
                int(data["cents"]),
                after_reversal=_reference(prior) if prior else None,
            )
        return JsonResponse({"id": str(result)}, status=201)
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
