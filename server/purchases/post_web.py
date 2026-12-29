"""Strict bounded JSON at the stock write boundary. Never return prices here."""

import json
import re
from collections.abc import Callable
from decimal import Decimal
from typing import Never
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_POST

from accounts.models import User
from accounts.principal import principal
from catalog.inputs import parse_digits
from shops.creation import RequestConflict
from shops.scope import ShopNotVisible

from .adjustments import adjust_stock
from .assignments import assign_delivery
from .confirmations import confirm_delivery
from .orders import place_order
from .receiving import receive_order
from .reversals import reverse_receipt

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


def _uuid(value: object) -> UUID:
    if not isinstance(value, str) or len(value) != 36:
        raise ValueError
    key = UUID(value)
    if key.version != 4 or str(key) != value:
        raise ValueError
    return key


def _endpoint(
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
            key = _uuid(data.pop("request_id", None))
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


def _purchase(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"supplier_id", "lines"}:
        raise ValueError
    supplier = data["supplier_id"]
    lines = data["lines"]
    if not isinstance(lines, list):
        raise InvalidPayload
    return place_order(
        user, shop, key, None if supplier == "" else _uuid(supplier), lines
    )


def _assign(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"purchase_id", "recipient_id"}:
        raise ValueError
    return assign_delivery(
        user, shop, key, _uuid(data["purchase_id"]), _uuid(data["recipient_id"])
    )


def _receive(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() == {"purchase_id"}:
        return receive_order(user, shop, key, _uuid(data["purchase_id"]))
    if data.keys() != {"assignment_id", "quantities"}:
        raise ValueError
    quantities = data["quantities"]
    if not isinstance(quantities, dict):
        raise InvalidPayload
    return confirm_delivery(user, shop, key, _uuid(data["assignment_id"]), quantities)


def _reverse(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"receipt_id"}:
        raise ValueError
    return reverse_receipt(user, shop, key, _uuid(data["receipt_id"]))


def _adjust(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {
        "product_id",
        "unit",
        "sequence",
        "reason",
        "quantity_thousandths",
    }:
        raise ValueError
    unit = data["unit"]
    reason = data["reason"]
    if not isinstance(unit, str) or not isinstance(reason, str):
        raise InvalidPayload
    # Unlike quantity, the sequence is a database bigint. Reserve its
    # final value for the increment performed when posting the movement.
    raw = data["sequence"]
    if not isinstance(raw, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", raw):
        raise ValueError
    sequence = int(raw)
    if sequence >= 2**63 - 1:
        raise ValueError
    thousandths = parse_digits(data["quantity_thousandths"])
    return adjust_stock(
        user,
        shop,
        key,
        _uuid(data["product_id"]),
        unit,
        sequence,
        reason,
        Decimal(f"{thousandths}e-3"),
    )


purchases = _endpoint(_purchase, 65536)
assignments = _endpoint(_assign)
receipts = _endpoint(_receive, 8192)
reversals = _endpoint(_reverse)
adjustments = _endpoint(_adjust)
