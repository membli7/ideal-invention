"""Accept an unitemised sale without exposing account or cost information."""

import re
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .amounts import record_amount


def _cents(raw: str) -> int:
    if not re.fullmatch(r"0|[1-9][0-9]{0,18}", raw):
        raise ValueError
    return int(raw)


@never_cache
@require_POST
@sensitive_variables()
def amount(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    data = parse_fields(
        request,
        {"request_id", "amount_cents", "cash_cents", "mpesa_cents"},
        max_bytes=2048,
    )
    if isinstance(data, HttpResponse):
        return data
    try:
        result = record_amount(
            user,
            shop_id,
            UUID(data["request_id"]),
            _cents(data["amount_cents"]),
            cash=_cents(data["cash_cents"]),
            mpesa=_cents(data["mpesa_cents"]),
        )
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
    return JsonResponse({"id": str(result)}, status=201)
