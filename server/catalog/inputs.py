"""Convert canonical string fields to exact product values before persistence."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from .models import MAX_CENTS, MAX_QUANTITY

PRODUCT_FIELDS = frozenset(
    {
        "request_id",
        "name_en",
        "name_sw",
        "unit",
        "barcode",
        "sell_price_cents",
        "reorder_thousandths",
    }
)


@dataclass(frozen=True)
class ProductInput:
    id: UUID
    name_en: str
    name_sw: str
    unit: str
    barcode: str | None
    sell_price_cents: int
    reorder_level: Decimal


def _label(value: object, limit: int) -> str:
    if (
        not isinstance(value, str)
        or not 1 <= len(value) <= limit
        or value != value.strip()
        or not value.isprintable()
    ):
        raise ValueError
    return value


def parse_digits(value: object) -> int:
    if not isinstance(value, str) or not re.fullmatch(r"0|[1-9][0-9]{0,15}", value):
        raise ValueError
    return int(value)


def parse_product(data: Mapping[str, object]) -> ProductInput:
    if data.keys() != PRODUCT_FIELDS:
        raise ValueError
    raw = data["request_id"]
    if not isinstance(raw, str) or len(raw) != 36:
        raise ValueError
    key = UUID(raw)
    if key.version != 4 or str(key) != raw:
        raise ValueError
    price = parse_digits(data["sell_price_cents"])
    thousandths = parse_digits(data["reorder_thousandths"])
    level = Decimal(f"{thousandths}e-3")
    if not 1 <= price <= MAX_CENTS or level > MAX_QUANTITY:
        raise ValueError
    return ProductInput(key, *product_labels(data), price, level)


def product_labels(data: Mapping[str, object]) -> tuple[str, str, str, str | None]:
    barcode = data["barcode"]
    if not isinstance(barcode, str) or not re.fullmatch(r"[!-~]{0,128}", barcode):
        raise ValueError
    return (
        _label(data["name_en"], 120),
        _label(data["name_sw"], 120),
        _label(data["unit"], 32),
        barcode or None,
    )
