"""Owner-only references for credit sales. Labels need not be unique."""

from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action, allows
from shops.scope import ShopNotVisible, shop_scope

from .models import Customer


def _validate_id(key: UUID) -> None:
    if not isinstance(key, UUID) or key.version != 4:
        raise ValueError


def resolve_customer(actor: Membership, key: UUID) -> Customer:
    """Resolve inside the current sale transaction, never by label."""
    if not actor.is_active or not allows(actor.role, Action.MANAGE_CREDIT):
        raise PermissionError
    _validate_id(key)
    try:
        return Customer.objects.get(pk=key, shop_id=actor.shop_id)
    except Customer.DoesNotExist:
        raise ShopNotVisible from None


def create_customer(user: User, shop_id: UUID, key: UUID, label: str) -> UUID:
    _validate_id(key)
    if (
        not isinstance(label, str)
        or not 1 <= len(label) <= 120
        or label.strip() != label
        or not label.isprintable()
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_CREDIT) as actor:
        try:
            with transaction.atomic():
                Customer.objects.create(
                    id=key, shop_id=shop_id, actor=actor, label=label
                )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                not isinstance(cause, UniqueViolation)
                or cause.diag.constraint_name != "customers_customer_pkey"
            ):
                raise
            if not Customer.objects.filter(
                pk=key, shop_id=shop_id, actor=actor, label=label
            ).exists():
                raise RequestConflict from None
    return key
