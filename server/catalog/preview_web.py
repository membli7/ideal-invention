from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from accounts.otp import allow_catalog_upload
from accounts.principal import principal
from shops.scope import ShopNotVisible

from .preview import preview_import
from .product_csv import MAX_BYTES, CsvLimit


@never_cache
@require_POST
@sensitive_variables()
def preview_products(request: HttpRequest, shop_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if not allow_catalog_upload(user.pk):
        return HttpResponse(status=429)
    if request.GET:
        return HttpResponse(status=400)
    params = request.content_params or {}
    if (
        request.content_type != "text/csv"
        or params.keys() - {"charset"}
        or params.get("charset", "utf-8").lower() != "utf-8"
    ):
        return HttpResponse(status=415)
    body = request.read(MAX_BYTES + 1)
    if len(body) > MAX_BYTES:
        return HttpResponse(status=413)
    try:
        return JsonResponse({"rows": preview_import(user, shop_id, body)})
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except CsvLimit:
        return HttpResponse(status=413)
    except ValueError:
        return HttpResponse(status=400)
