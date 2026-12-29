from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .suppliers import create_supplier, list_suppliers


@never_cache
@require_http_methods(["GET", "POST"])
def suppliers(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    try:
        if request.method == "GET":
            params = request.GET
            if (
                request.read(1)
                or params.keys() - {"q", "cursor"}
                or any(len(values) != 1 for _, values in params.lists())
            ):
                return HttpResponse(status=400)
            return JsonResponse(
                list_suppliers(
                    user, shop_id, term=params.get("q"), cursor=params.get("cursor")
                )
            )
        data = parse_fields(request, {"request_id", "name"}, max_bytes=2048)
        if isinstance(data, HttpResponse):
            return data
        key = create_supplier(user, shop_id, UUID(data["request_id"]), data["name"])
        return JsonResponse({"id": str(key)}, status=201)
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
