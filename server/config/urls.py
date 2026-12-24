from django.http import HttpRequest, JsonResponse
from django.urls import path
from django.views.decorators.http import require_GET

from accounts import web


@require_GET
def health(request: HttpRequest) -> JsonResponse:
    return JsonResponse({"status": "ok"})


urlpatterns = [
    path("health", health),
    path("auth/csrf", web.csrf_cookie),
    path("auth/otp/request", web.otp_request),
    path("auth/otp/verify", web.otp_verify),
    path("auth/logout", web.sign_out),
    path("auth/devices", web.own_devices),
    path("auth/devices/<uuid:device_id>/revoke", web.revoke_own_device),
]
