"""A supplier ID doubles as the immutable creation request ID."""

import json
from uuid import UUID

from django.core import signing
from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Supplier

PAGE_SIZE = 50


def _validate_name(name: str) -> None:
    if (
        not isinstance(name, str)
        or not 1 <= len(name) <= 120
        or name.strip() != name
        or not name.isprintable()
    ):
        raise ValueError


def create_supplier(user: User, shop_id: UUID, key: UUID, name: str) -> UUID:
    if not isinstance(key, UUID) or key.version != 4:
        raise ValueError
    _validate_name(name)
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


def list_suppliers(
    user: User, shop_id: UUID, *, term: str | None, cursor: str | None
) -> dict[str, object]:
    if term is not None:
        _validate_name(term)
    with shop_scope(user, shop_id, Action.RECEIVE_STOCK) as member:
        rows = Supplier.objects.filter(shop_id=shop_id)
        if term is not None:
            rows = rows.filter(name__icontains=term)
        scope = json.dumps([str(member.pk), str(shop_id), member.role, term])
        signer = signing.Signer(salt="purchases.suppliers." + scope)
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                after = UUID(signer.unsign(cursor))
            except signing.BadSignature:
                raise ValueError from None
            rows = rows.filter(pk__gt=after)
        items = list(rows.order_by("pk").values_list("pk", "name")[: PAGE_SIZE + 1])
        page = items[:PAGE_SIZE]
        return {
            "suppliers": [{"id": str(key), "name": name} for key, name in page],
            "next": signer.sign(str(page[-1][0])) if len(items) > PAGE_SIZE else None,
        }
