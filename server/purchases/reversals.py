"""Append exact inverses for a receipt whose movements are all still current."""

from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .locking import lock_stock
from .models import StockMovement, StockReceipt, StockReversal


def reverse_receipt(user: User, shop_id: UUID, key: UUID, original_id: UUID) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(original_id, UUID)
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_PURCHASES) as actor:
        if not StockReceipt.objects.filter(shop_id=shop_id, pk=original_id).exists():
            raise ShopNotVisible
        lock_stock(shop_id)
        prior = StockReversal.objects.filter(
            shop_id=shop_id, original_id=original_id
        ).first()
        if prior is not None:
            if prior.pk != key or prior.actor_id != actor.pk:
                raise RequestConflict
            return key

        history = StockMovement.objects.filter(shop_id=shop_id)
        originals = list(history.filter(receipt_id=original_id).order_by("product_id"))
        latest = (
            history.filter(product_id__in=[row.product_id for row in originals])
            .order_by("product_id", "-sequence")
            .distinct("product_id")
            .values_list("pk", flat=True)
        )
        if not originals or list(latest) != [row.pk for row in originals]:
            raise RequestConflict
        try:
            reversal = StockReversal.objects.create(
                id=key, shop_id=shop_id, actor=actor, original_id=original_id
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                isinstance(cause, UniqueViolation)
                and cause.diag.constraint_name == "purchases_stockreversal_pkey"
            ):
                raise RequestConflict from None
            raise
        StockMovement.objects.bulk_create(
            [
                StockMovement(
                    shop_id=shop_id,
                    product_id=row.product_id,
                    reversal=reversal,
                    reverses=row,
                    sequence=row.sequence + 1,
                    unit=row.unit,
                    before_quantity=row.after_quantity,
                    before_cents=row.after_cents,
                    after_quantity=row.before_quantity,
                    after_cents=row.before_cents,
                    shortfall=row.shortfall,
                    reconcile_cents=row.reconcile_cents,
                )
                for row in originals
            ]
        )
    return key
