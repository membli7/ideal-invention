"""Post sales and retrieve individual receipts without private valuations."""

import re
from decimal import Decimal
from uuid import UUID

from django.http import HttpRequest, HttpResponse, JsonResponse
from django.views.decorators.cache import never_cache
from django.views.decorators.debug import sensitive_variables
from django.views.decorators.http import require_GET

from accounts.models import User
from accounts.principal import principal
from shops.scope import ShopNotVisible
from shops.write import Payload, request_uuid, write_endpoint

from .amounts import record_amount
from .posting import record_items
from .receipts import receipt
from .refunds import return_receipt_item


def _cents(raw: object) -> int:
    if not isinstance(raw, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", raw):
        raise ValueError
    return int(raw)


def _amount(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    paid_fields = {"amount_cents", "cash_cents", "mpesa_cents"}
    on_credit = data.keys() == paid_fields | {"credit_cents", "customer_id"}
    if not on_credit and data.keys() != paid_fields:
        raise ValueError
    return record_amount(
        user,
        shop,
        key,
        _cents(data["amount_cents"]),
        cash=_cents(data["cash_cents"]),
        mpesa=_cents(data["mpesa_cents"]),
        credit=_cents(data["credit_cents"]) if on_credit else 0,
        customer_id=request_uuid(data["customer_id"]) if on_credit else None,
    )


def _items(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"lines", "cash_cents", "mpesa_cents"}:
        raise ValueError
    return record_items(
        user,
        shop,
        key,
        data["lines"],
        cash=_cents(data["cash_cents"]),
        mpesa=_cents(data["mpesa_cents"]),
    )


def _return_item(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {
        "sale_id",
        "product_id",
        "quantity_thousandths",
        "cash_cents",
        "mpesa_cents",
        "disposition",
    }:
        raise ValueError
    units = data["quantity_thousandths"]
    if not isinstance(units, str) or not re.fullmatch(r"[1-9][0-9]{0,15}", units):
        raise ValueError
    return return_receipt_item(
        user,
        shop,
        key,
        request_uuid(data["sale_id"]),
        request_uuid(data["product_id"]),
        Decimal(f"{units}e-3"),
        disposition=data["disposition"],
        cash=_cents(data["cash_cents"]),
        mpesa=_cents(data["mpesa_cents"]),
    )


returns = write_endpoint(_return_item)
amount = write_endpoint(_amount)
items = write_endpoint(_items, 65536)


@never_cache
@require_GET
@sensitive_variables()
def read_receipt(request: HttpRequest, shop_id: UUID, sale_id: UUID) -> HttpResponse:
    user = principal(request)
    if user is None:
        return HttpResponse(status=401, headers={"WWW-Authenticate": "Bearer"})
    if request.GET or request.read(1):
        return HttpResponse(status=400)
    try:
        return JsonResponse(receipt(user, shop_id, sale_id))
    except ShopNotVisible:
        return HttpResponse(status=404)
    except PermissionError:
        return HttpResponse(status=403)
    except ValueError:
        return HttpResponse(status=400)
