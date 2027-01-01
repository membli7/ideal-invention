"""Select or add a private customer reference while recording an owner sale."""

from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .credit import create_customer, customer_choices


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def customers(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    try:
        if request.method == "GET":
            params = request.GET
            if (
                request.read(1)
                or params.keys() - {"cursor"}
                or len(params.getlist("cursor")) > 1
            ):
                return HttpResponse(status=400)
            return JsonResponse(customer_choices(user, shop_id, params.get("cursor")))
        data = parse_fields(request, {"request_id", "label"}, max_bytes=2048)
        if isinstance(data, HttpResponse):
            return data
        key = create_customer(user, shop_id, UUID(data["request_id"]), data["label"])
        return JsonResponse({"id": str(key)}, status=201)
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
