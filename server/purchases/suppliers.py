"""A supplier ID doubles as the immutable creation request ID."""

from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Supplier


def create_supplier(user: User, shop_id: UUID, key: UUID, name: str) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(name, str)
        or not 1 <= len(name) <= 120
        or name.strip() != name
        or not name.isprintable()
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_SUPPLIERS) as member:
        try:
            with transaction.atomic():
                Supplier.objects.create(
                    id=key, shop_id=shop_id, actor=member, name=name
                )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                not isinstance(cause, UniqueViolation)
                or cause.diag.constraint_name != "purchases_supplier_pkey"
            ):
                raise
            if not Supplier.objects.filter(
                pk=key, shop_id=shop_id, actor=member, name=name
            ).exists():
                raise RequestConflict from None
    return key
