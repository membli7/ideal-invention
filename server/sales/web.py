"""Record seller-reported tender and return only the sale ID."""

import re
from uuid import UUID

from accounts.models import User
from shops.write import Payload, write_endpoint

from .amounts import record_amount
from .posting import record_items


def _cents(raw: object) -> int:
    if not isinstance(raw, str) or not re.fullmatch(r"0|[1-9][0-9]{0,18}", raw):
        raise ValueError
    return int(raw)


def _amount(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"amount_cents", "cash_cents", "mpesa_cents"}:
        raise ValueError
    return record_amount(
        user,
        shop,
        key,
        _cents(data["amount_cents"]),
        cash=_cents(data["cash_cents"]),
        mpesa=_cents(data["mpesa_cents"]),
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


amount = write_endpoint(_amount)
items = write_endpoint(_items, 65536)
