from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.http import require_http_methods

from accounts.payload import parse_fields
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .creation import create_product
from .inputs import PRODUCT_FIELDS
from .listing import list_products


@never_cache
@require_http_methods(["GET", "POST"])
def products(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if request.method == "GET":
        params = request.GET
        if (
            request.read(1)
            or params.keys() - {"q", "barcode", "cursor", "archived"}
            or any(len(values) != 1 for _, values in params.lists())
            or params.get("archived", "0") not in {"0", "1"}
        ):
            return HttpResponse(status=400)
        try:
            page, can_manage = list_products(
                user,
                shop_id,
                term=params.get("q"),
                barcode=params.get("barcode"),
                archived=params.get("archived") == "1",
                cursor=params.get("cursor"),
            )
            response = JsonResponse(page)
            if can_manage:
                response["X-Can-Manage-Products"] = "1"
            return response
        except ShopNotVisible:
            return HttpResponse(status=404)
        except PermissionError:
            return HttpResponse(status=403)
        except ValueError:
            return HttpResponse(status=400)
    data = parse_fields(request, PRODUCT_FIELDS, max_bytes=4096)
    if isinstance(data, HttpResponse):
        return data
    try:
        product_id = create_product(user, shop_id, data)
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
    return JsonResponse({"id": str(product_id), "version": 1}, status=201)
