from django.conf import settings
from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET

from accounts.android_tokens import authenticate_access
from accounts.models import User

from .listing import list_shops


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
@require_GET
def shops(request: HttpRequest) -> HttpResponse:
    user = _principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if (
        request.read(1)
        or request.GET.keys() - {"cursor"}
        or len(request.GET.getlist("cursor")) > 1
    ):
        return HttpResponse(status=400)
    try:
        return JsonResponse(list_shops(user, request.GET.get("cursor")))
    except ValueError:
        return HttpResponse(status=400)
