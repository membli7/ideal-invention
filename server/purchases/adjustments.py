"""Record a physical count or loss against an explicit stock version."""

from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError
from django.utils.timezone import now
from psycopg.errors import UniqueViolation

from accounts.models import User
from catalog.models import Product
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .locking import lock_stock
from .models import StockMovement
from .valuation import Stock, adjust


def adjust_stock(
    user: User,
    shop_id: UUID,
    key: UUID,
    product_id: UUID,
    unit: str,
    base_sequence: int,
    reason: str,
    quantity: Decimal,
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(product_id, UUID)
        or not isinstance(unit, str)
        or not 1 <= len(unit) <= 32
        or not unit.isprintable()
        or type(base_sequence) is not int
        or not 0 <= base_sequence < 2**63 - 1
        or not isinstance(reason, str)
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.ADJUST_STOCK) as actor:
        lock_stock(shop_id)
        rows = StockMovement.objects.filter(shop_id=shop_id)
        prior = rows.filter(pk=key).first()
        if prior:
            if (
                prior.adjusted_by_id,
                prior.product_id,
                prior.unit,
                prior.sequence,
                prior.reason,
            ) != (actor.pk, product_id, unit, base_sequence + 1, reason):
                raise RequestConflict
            snapshot = Stock(prior.before_quantity, prior.before_cents)
            if adjust(snapshot, reason, quantity).quantity != prior.after_quantity:
                raise RequestConflict
            return key
        product = Product.objects.filter(
            pk=product_id, shop_id=shop_id, is_archived=False
        ).first()
        if product is None:
            raise ShopNotVisible
        head = rows.filter(product_id=product_id).order_by("-sequence").first()
        if product.unit != unit or base_sequence != (head.sequence if head else 0):
            raise RequestConflict
        before = (
            Stock(head.after_quantity, head.after_cents)
            if head
            else Stock(Decimal(0), 0)
        )
        after = adjust(before, reason, quantity)
        try:
            StockMovement.objects.create(
                id=key,
                shop_id=shop_id,
                product=product,
                unit=unit,
                sequence=base_sequence + 1,
                reason=reason,
                adjusted_by=actor,
                adjusted_at=now(),
                before_quantity=before.quantity,
                before_cents=before.value_cents,
                after_quantity=after.quantity,
                after_cents=after.value_cents,
                shortfall=Decimal(0),
                reconcile_cents=0,
            )
        except IntegrityError as exc:
            if isinstance(exc.__cause__, UniqueViolation):
                raise RequestConflict from None
            raise
        return key
