"""Post an owner-priced purchase exactly once, in a single shop transaction."""

from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError, connection
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import Purchase, PurchaseLine, StockMovement, StockReceipt
from .valuation import Stock, receive


def _lock_stock(shop_id: UUID) -> None:
    # All stock writers take this transaction-scoped lock before reading
    # balances. A key collision only serializes two otherwise independent shops.
    with connection.cursor() as cursor:
        cursor.execute(
            "SELECT pg_advisory_xact_lock(%s::bigint)", [shop_id.int % (2**63)]
        )


def _post(receipt: StockReceipt, order: Purchase) -> None:
    shop = order.shop_id
    lines = list(
        PurchaseLine.objects.filter(
            shop_id=shop,
            purchase=order,
            product__shop_id=shop,
            product__is_archived=False,
        )
        .select_related("product")
        .order_by("position")
    )
    if len(lines) != order.line_count or any(
        line.unit != line.product.unit for line in lines
    ):
        raise RequestConflict

    latest = (
        StockMovement.objects.filter(
            shop_id=shop, product_id__in=[line.product_id for line in lines]
        )
        .order_by("product_id", "-sequence")
        .distinct("product_id")
    )
    balances = {row.product_id: row for row in latest}
    movements = []
    for line in lines:
        previous = balances.get(line.product_id)
        before = (
            Stock(Decimal(0), 0)
            if previous is None
            else Stock(previous.after_quantity, previous.after_cents)
        )
        result = receive(before, line.quantity, line.cost_cents)
        movements.append(
            StockMovement(
                shop_id=shop,
                product_id=line.product_id,
                receipt=receipt,
                line=line,
                unit=line.unit,
                sequence=1 if previous is None else previous.sequence + 1,
                before_quantity=before.quantity,
                before_cents=before.value_cents,
                after_quantity=result.after.quantity,
                after_cents=result.after.value_cents,
                shortfall=result.shortfall,
                reconcile_cents=result.reconcile_cents,
            )
        )
    StockMovement.objects.bulk_create(movements)


def receive_order(user: User, shop_id: UUID, key: UUID, purchase_id: UUID) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(purchase_id, UUID)
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.RECEIVE_STOCK) as member:
        # Priced lines are owner-only. An unassigned attendant sees no order.
        order = Purchase.objects.filter(shop_id=shop_id, pk=purchase_id).first()
        if order is None:
            raise ShopNotVisible
        _lock_stock(shop_id)
        existing = StockReceipt.objects.filter(shop_id=shop_id, purchase=order).first()
        if existing is not None:
            if existing.pk != key or existing.actor_id != member.pk:
                raise RequestConflict
            return key
        try:
            receipt = StockReceipt.objects.create(
                id=key, shop_id=shop_id, purchase=order, actor=member
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                isinstance(cause, UniqueViolation)
                and cause.diag.constraint_name == "purchases_stockreceipt_pkey"
            ):
                raise RequestConflict from None
            raise
        _post(receipt, order)
    return key
