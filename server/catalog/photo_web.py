from urllib.parse import urlencode
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_http_methods

from accounts.models import User
from accounts.otp import allow_catalog_upload
from accounts.principal import principal
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .inputs import parse_digits
from .photo import MAX_UPLOAD
from .photo_access import read_photo
from .photo_store import save_photo


@sensitive_variables()
def _upload(
    request: HttpRequest, user: User, shop_id: UUID, product_id: UUID
) -> HttpResponse:
    if not allow_catalog_upload(user.pk):
        return HttpResponse(status=429)
    if request.GET:
        return HttpResponse(status=400)
    if request.content_type != "image/jpeg" or request.content_params:
        return HttpResponse(status=415)
    key = request.headers.get("Idempotency-Key", "")
    if len(key) != 36 or str(UUID(key)) != key:
        raise ValueError
    version = parse_digits(request.headers.get("X-Product-Version"))
    data = request.read(MAX_UPLOAD + 1)
    if len(data) > MAX_UPLOAD:
        return HttpResponse(status=413)
    identifier = save_photo(user, shop_id, product_id, UUID(key), version, data)
    return JsonResponse({"id": str(identifier), "version": version + 1}, status=201)


@never_cache
@require_http_methods(["GET", "POST"])
@sensitive_variables()
def product_photo(
    request: HttpRequest, shop_id: UUID, product_id: UUID
) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    try:
        if request.method == "POST":
            return _upload(request, user, shop_id, product_id)
        if request.GET and (
            set(request.GET) != {"ticket"} or len(request.GET.getlist("ticket")) != 1
        ):
            return HttpResponse(status=400)
        value = read_photo(user, shop_id, product_id, request.GET.get("ticket"))
        if isinstance(value, str):
            path = f"/shops/{shop_id}/products/{product_id}/photo"
            return JsonResponse({"url": path + "?" + urlencode({"ticket": value})})
        return HttpResponse(
            value,
            content_type="image/jpeg",
            headers={
                "Cross-Origin-Resource-Policy": "same-origin",
                "Referrer-Policy": "no-referrer",
            },
        )
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except RequestConflict:
        return HttpResponse(status=409)
    except ValueError:
        return HttpResponse(status=400)
