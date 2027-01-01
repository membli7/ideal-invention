"""Canonical sale requests and server-priced results, before posting."""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from decimal import Decimal
from uuid import UUID

from catalog.inputs import parse_digits
from catalog.models import MAX_QUANTITY
from purchases.valuation import Stock
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action, allows
from shops.scope import ShopNotVisible

from .payment import Settlement, settle
from .pricing import PricedItem, price_item

MAX_ITEMS = 100
_FIELDS = frozenset({"product_id", "unit", "quantity_thousandths", "discount_cents"})


@dataclass(frozen=True, slots=True)
class Item:
    product_id: UUID
    unit: str
    quantity: Decimal
    discount_cents: int


@dataclass(frozen=True, slots=True)
class Snapshot:
    unit: str
    unit_price_cents: int
    before: Stock
    last_known: Stock | None = None


@dataclass(frozen=True, slots=True)
class PricedLine(Item):
    unit_price_cents: int
    price: PricedItem


@dataclass(frozen=True, slots=True)
class Basket:
    """Internal only. Never serialize cost or stock snapshots to an attendant."""

    lines: tuple[PricedLine, ...]
    settlement: Settlement


def parse_basket(raw: object, role: str) -> tuple[Item, ...]:
    """One line per product prevents rounding twice against the same balance."""
    if not allows(role, Action.RECORD_SALE):
        raise PermissionError
    if not isinstance(raw, list) or not 1 <= len(raw) <= MAX_ITEMS:
        raise ValueError
    items: dict[UUID, Item] = {}
    for row in raw:
        if not isinstance(row, dict) or row.keys() != _FIELDS:
            raise ValueError
        key, unit, discount = row["product_id"], row["unit"], row["discount_cents"]
        if not isinstance(key, str) or len(key) != 36:
            raise ValueError
        product = UUID(key)
        quantity = Decimal(f"{parse_digits(row['quantity_thousandths'])}e-3")
        if (
            product.version != 4
            or str(product) != key
            or product in items
            or not isinstance(unit, str)
            or not 1 <= len(unit) <= 32
            or not unit.isprintable()
            or unit.strip() != unit
            or not 0 < quantity <= MAX_QUANTITY
            or not isinstance(discount, str)
            or not re.fullmatch(r"0|[1-9][0-9]{0,18}", discount)
            or int(discount) >= 2**63
        ):
            raise ValueError
        if discount != "0" and role != Membership.Role.OWNER:
            raise PermissionError
        items[product] = Item(product, unit, quantity, int(discount))
    return tuple(items[key] for key in sorted(items))


def price_basket(
    items: tuple[Item, ...],
    snapshots: Mapping[UUID, Snapshot],
    role: str,
    *,
    cash: int = 0,
    mpesa: int = 0,
    credit: int = 0,
    customer_id: UUID | None = None,
) -> Basket:
    """Caller supplies parsed items and locked active products in the same shop."""
    if not allows(role, Action.RECORD_SALE):
        raise PermissionError
    if not 1 <= len(items) <= MAX_ITEMS or len({i.product_id for i in items}) != len(
        items
    ):
        raise ValueError
    lines = []
    for item in items:
        current = snapshots.get(item.product_id)
        if current is None:
            raise ShopNotVisible
        if current.unit != item.unit:
            raise RequestConflict
        price = price_item(
            current.before,
            current.unit_price_cents,
            item.quantity,
            discount_cents=item.discount_cents,
            last_known=current.last_known,
        )
        lines.append(
            PricedLine(
                item.product_id,
                item.unit,
                item.quantity,
                item.discount_cents,
                current.unit_price_cents,
                price,
            )
        )
    # The posting service must resolve any credit customer in the locked shop.
    payment = settle(
        tuple(line.price for line in lines),
        role,
        cash=cash,
        mpesa=mpesa,
        credit=credit,
        customer_id=customer_id,
    )
    return Basket(tuple(lines), payment)
