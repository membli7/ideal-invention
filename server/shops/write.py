"""Bounded JSON for shop writes that return only a record ID."""

import json
from collections.abc import Callable
from typing import Never
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.principal import principal

from .creation import RequestConflict
from .scope import ShopNotVisible

type Payload = dict[str, object]
type Operation = Callable[[User, UUID, UUID, Payload], UUID]


class InvalidPayload(TypeError):
    """The JSON shape does not match the operation."""


def _unique(pairs: list[tuple[str, object]]) -> Payload:
    data: Payload = {}
    for k, v in pairs:
        if k in data:
            raise ValueError
        data[k] = v
    return data


def _reject_number(_: str) -> Never:
    raise ValueError


def request_uuid(value: object) -> UUID:
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError
    key = UUID(value)
    if key.version != 4 or str(key) != value:
        raise ValueError
    return key


def write_endpoint(
    operation: Operation, limit: int = 2048
) -> Callable[[HttpRequest, UUID], HttpResponse]:
    @never_cache
    @require_POST
    @sensitive_variables()
    def post(request: HttpRequest, shop_id: UUID) -> HttpResponse:
        user = principal(request)
        if user is None:
            return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
        if request.GET:
            return HttpResponse(status=400)
        if request.content_type != "application/json":
            return HttpResponse(status=415)
        body = request.read(limit + 1)
        if len(body) > limit:
            return HttpResponse(status=413)
        try:
            data = json.loads(
                body.decode("utf-8"),
                object_pairs_hook=_unique,
                parse_float=_reject_number,
                parse_int=_reject_number,
                parse_constant=_reject_number,
            )
            if not isinstance(data, dict):
                raise InvalidPayload
            key = request_uuid(data.pop("request_id", None))
            result = operation(user, shop_id, key, data)
        except ShopNotVisible:
            return HttpResponse(status=404)
        except PermissionError:
            return HttpResponse(status=403)
        except RequestConflict:
            return HttpResponse(status=409)
        except (ValueError, InvalidPayload, RecursionError):
            return HttpResponse(status=400)
        return JsonResponse({"id": str(result)}, status=201)

    return post
