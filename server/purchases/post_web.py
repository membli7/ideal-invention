"""Strict bounded JSON at the stock write boundary. Never return prices here."""

import re
from decimal import Decimal
from uuid import UUID

from accounts.models import User
from catalog.inputs import parse_digits
from shops.write import InvalidPayload, Payload, request_uuid, write_endpoint

from .adjustments import adjust_stock
from .assignments import assign_delivery
from .confirmations import confirm_delivery
from .orders import place_order
from .receiving import receive_order
from .reversals import reverse_receipt


def _purchase(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"supplier_id", "lines"}:
        raise ValueError
    supplier = data["supplier_id"]
    lines = data["lines"]
    if not isinstance(lines, list):
        raise InvalidPayload
    return place_order(
        user, shop, key, None if supplier == "" else request_uuid(supplier), lines
    )


def _assign(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"purchase_id", "recipient_id"}:
        raise ValueError
    return assign_delivery(
        user,
        shop,
        key,
        request_uuid(data["purchase_id"]),
        request_uuid(data["recipient_id"]),
    )


def _receive(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() == {"purchase_id"}:
        return receive_order(user, shop, key, request_uuid(data["purchase_id"]))
    if data.keys() != {"assignment_id", "quantities"}:
        raise ValueError
    quantities = data["quantities"]
    if not isinstance(quantities, dict):
        raise InvalidPayload
    return confirm_delivery(
        user, shop, key, request_uuid(data["assignment_id"]), quantities
    )


def _reverse(user: User, shop: UUID, key: UUID, data: Payload) -> UUID:
    if data.keys() != {"receipt_id"}:
        raise ValueError
    return reverse_receipt(user, shop, key, request_uuid(data["receipt_id"]))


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
        request_uuid(data["product_id"]),
        unit,
        sequence,
        reason,
        Decimal(f"{thousandths}e-3"),
    )


purchases = write_endpoint(_purchase, 65536)
assignments = write_endpoint(_assign)
receipts = write_endpoint(_receive, 8192)
reversals = write_endpoint(_reverse)
adjustments = write_endpoint(_adjust)
