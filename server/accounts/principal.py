"""Resolve a browser or Android principal, refusing mixed credentials."""

from django.conf import settings
from django.http import HttpRequest
from django.views.decorators.debug import sensitive_variables

from .android_tokens import authenticate_access
from .models import User


@sensitive_variables()
def principal(request: HttpRequest) -> User | None:
    authorization = request.headers.get("Authorization")
    if authorization is None:
        return request.user if isinstance(request.user, User) else None
    if settings.SESSION_COOKIE_NAME in request.COOKIES:
        return None
    scheme, _, token = authorization.partition(" ")
    if scheme.lower() != "bearer":
        return None
    return authenticate_access(token)
