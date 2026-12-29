"""Authorize prices separately from the physical receipt of goods."""

from collections.abc import Mapping, Sequence
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from catalog.inputs import parse_digits
from catalog.models import MAX_CENTS, MAX_QUANTITY, Product
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import MAX_LINES, Purchase, PurchaseLine, Supplier

type Lines = dict[UUID, tuple[str, Decimal, int]]


def _parse(lines: Sequence[Mapping[str, object]]) -> Lines:
    if not isinstance(lines, (list, tuple)) or not 1 <= len(lines) <= MAX_LINES:
        raise ValueError
    result: Lines = {}
    for line in lines:
        if not isinstance(line, Mapping) or line.keys() != {
            "product_id",
            "unit",
            "quantity_thousandths",
            "cost_cents",
        }:
            raise ValueError
        raw = line["product_id"]
        if not isinstance(raw, str) or len(raw) != 36:
            raise ValueError
        product_id = UUID(raw)
        unit = line["unit"]
        qty = Decimal(f"{parse_digits(line['quantity_thousandths'])}e-3")
        cost = parse_digits(line["cost_cents"])
        if (
            str(product_id) != raw
            or product_id in result
            or not isinstance(unit, str)
            or not 1 <= len(unit) <= 32
            or not unit.isprintable()
            or unit.strip() != unit
            or not 0 < qty <= MAX_QUANTITY
            or cost > MAX_CENTS
        ):
            raise ValueError
        result[product_id] = (unit, qty, cost)
    return result


def place_order(
    user: User,
    shop_id: UUID,
    key: UUID,
    supplier_id: UUID | None,
    lines: Sequence[Mapping[str, object]],
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or (supplier_id is not None and not isinstance(supplier_id, UUID))
    ):
        raise ValueError
    values = _parse(lines)
    with shop_scope(user, shop_id, Action.MANAGE_PURCHASES) as actor:
        if (
            supplier_id is not None
            and not Supplier.objects.filter(shop_id=shop_id, pk=supplier_id).exists()
        ):
            raise ShopNotVisible
        try:
            with transaction.atomic():
                order = Purchase.objects.create(
                    id=key,
                    shop_id=shop_id,
                    actor=actor,
                    supplier_id=supplier_id,
                    line_count=len(values),
                    total_cents=sum(cost for _, _, cost in values.values()),
                )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                not isinstance(cause, UniqueViolation)
                or cause.diag.constraint_name != "purchases_purchase_pkey"
            ):
                raise
            if not Purchase.objects.filter(
                shop_id=shop_id, pk=key, actor=actor, supplier_id=supplier_id
            ).exists():
                raise RequestConflict from None
            saved = PurchaseLine.objects.filter(shop_id=shop_id, purchase_id=key)
            if values != {
                r.product_id: (r.unit, r.quantity, r.cost_cents) for r in saved
            }:
                raise RequestConflict from None
            return key

        units = dict(
            Product.objects.filter(
                shop_id=shop_id, pk__in=values.keys(), is_archived=False
            ).values_list("pk", "unit")
        )
        if units.keys() != values.keys():
            raise ShopNotVisible
        rows = []
        for position, (product_id, (unit, qty, cost)) in enumerate(
            sorted(values.items()), 1
        ):
            if units[product_id] != unit:
                raise RequestConflict
            rows.append(
                PurchaseLine(
                    shop_id=shop_id,
                    purchase=order,
                    product_id=product_id,
                    position=position,
                    unit=unit,
                    quantity=qty,
                    cost_cents=cost,
                )
            )
        PurchaseLine.objects.bulk_create(rows)
    return key
