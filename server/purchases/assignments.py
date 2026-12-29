"""Assign a whole delivery. Keep purchase prices behind owner-only policies."""

from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .locking import lock_stock
from .models import DeliveryAssignment, DeliveryItem, Purchase, StockReceipt


def assign_delivery(
    user: User, shop_id: UUID, key: UUID, purchase_id: UUID, recipient_id: UUID
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(purchase_id, UUID)
        or not isinstance(recipient_id, UUID)
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_STAFF) as actor:
        lock_stock(shop_id)
        target = Membership.objects.filter(
            shop_id=shop_id,
            pk=recipient_id,
            role=Membership.Role.ATTENDANT,
            is_active=True,
        ).first()
        if (
            target is None
            or not Purchase.objects.filter(shop_id=shop_id, pk=purchase_id).exists()
        ):
            raise ShopNotVisible
        existing = DeliveryAssignment.objects.filter(
            shop_id=shop_id, purchase_id=purchase_id
        ).first()
        if existing:
            if (
                existing.pk,
                existing.actor_id,
                existing.recipient_id,
                existing.access_version,
            ) != (key, actor.pk, target.pk, target.access_version):
                raise RequestConflict
            return key
        if StockReceipt.objects.filter(
            shop_id=shop_id, purchase_id=purchase_id
        ).exists():
            raise RequestConflict
        try:
            DeliveryAssignment.objects.create(
                id=key,
                actor=actor,
                shop_id=shop_id,
                recipient=target,
                access_version=target.access_version,
                purchase_id=purchase_id,
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                isinstance(cause, UniqueViolation)
                and cause.diag.constraint_name == "purchases_deliveryassignment_pkey"
            ):
                raise RequestConflict from None
            raise
        return key


def delivery_items(
    user: User, shop_id: UUID, assignment_id: UUID
) -> list[dict[str, str]]:
    with shop_scope(user, shop_id, Action.RECEIVE_STOCK):
        rows = DeliveryItem.objects.filter(
            shop_id=shop_id, assignment_id=assignment_id
        ).order_by("product_id")
        items = []
        for row in rows:
            numerator, denominator = row.quantity.as_integer_ratio()
            items.append(
                {
                    "product_id": str(row.product_id),
                    "unit": row.unit,
                    "quantity_thousandths": str(numerator * 1000 // denominator),
                }
            )
        if not items:
            raise ShopNotVisible
        return items
