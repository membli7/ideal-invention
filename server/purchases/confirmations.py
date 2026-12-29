"""Accept exact assigned quantities without loading prices in the caller's scope."""

from collections.abc import Mapping
from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import CheckViolation, UniqueViolation

from accounts.models import User
from catalog.inputs import parse_digits
from catalog.models import MAX_QUANTITY
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .locking import lock_stock
from .models import MAX_LINES, DeliveryAssignment, DeliveryConfirmation


def confirm_delivery(
    user: User,
    shop_id: UUID,
    key: UUID,
    assignment_id: UUID,
    quantities: Mapping[str, str],
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(assignment_id, UUID)
        or not isinstance(quantities, Mapping)
        or not 1 <= len(quantities) <= MAX_LINES
    ):
        raise ValueError
    payload = dict(quantities)
    for pk, qty in payload.items():
        if (
            not isinstance(pk, str)
            or len(pk) != 36
            or str(UUID(pk)) != pk
            or not 0 < Decimal(f"{parse_digits(qty)}e-3") <= MAX_QUANTITY
        ):
            raise ValueError
    with shop_scope(user, shop_id, Action.RECEIVE_STOCK) as actor:
        if actor.role != Membership.Role.ATTENDANT:
            raise PermissionError
        lock_stock(shop_id)
        if not DeliveryAssignment.objects.filter(
            shop_id=shop_id, pk=assignment_id, recipient=actor
        ).exists():
            raise ShopNotVisible
        prior = DeliveryConfirmation.objects.filter(
            shop_id=shop_id, assignment_id=assignment_id, actor=actor
        ).first()
        if prior is not None:
            if prior.pk != key or prior.quantities != payload:
                raise RequestConflict
            return key
        try:
            DeliveryConfirmation.objects.create(
                id=key,
                shop_id=shop_id,
                assignment_id=assignment_id,
                actor=actor,
                quantities=payload,
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if isinstance(cause, UniqueViolation) or (
                isinstance(cause, CheckViolation)
                and cause.diag.constraint_name == "delivery_match"
            ):
                raise RequestConflict from None
            raise
    return key
