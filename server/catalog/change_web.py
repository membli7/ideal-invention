"""Only explicit replacements and archives may modify a product."""

from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_POST

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .changes import change_product
from .inputs import PRODUCT_FIELDS


@never_cache
@require_POST
def edit_product(request: HttpRequest, shop_id: UUID, product_id: UUID) -> HttpResponse:
    return _change(request, shop_id, product_id, archive=False)


@never_cache
@require_POST
def archive_product(
    request: HttpRequest, shop_id: UUID, product_id: UUID
) -> HttpResponse:
    return _change(request, shop_id, product_id, archive=True)


def _change(
    request: HttpRequest, shop_id: UUID, product_id: UUID, *, archive: bool
) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    fields = {"request_id", "version"} if archive else PRODUCT_FIELDS | {"version"}
    data = parse_fields(request, fields, max_bytes=4096)
    if isinstance(data, HttpResponse):
        return data
    try:
        version = change_product(user, shop_id, product_id, data, archive=archive)
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
    return JsonResponse({"id": str(product_id), "version": version})
