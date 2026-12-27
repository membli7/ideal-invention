"""Idempotent product creation. The client UUID is also the product ID."""

import hashlib
import json
from collections.abc import Mapping
from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import shop_scope

from .inputs import ProductInput, parse_product
from .models import Product


def create_product(user: User, shop_id: UUID, data: Mapping[str, object]) -> UUID:
    payload = dict(data)
    value = parse_product(payload)
    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS) as actor:
        return _insert(shop_id, actor.pk, payload, value)


def _insert(
    shop_id: UUID, actor_id: UUID, payload: Mapping[str, object], value: ProductInput
) -> UUID:
    # Include the original actor and fields even after a later edit or archive.
    canonical = json.dumps(
        ["product-v1", str(shop_id), str(actor_id), payload],
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    try:
        # A savepoint keeps the scoped transaction usable after a concurrent insert.
        with transaction.atomic():
            Product.objects.create(
                id=value.id,
                shop_id=shop_id,
                name_en=value.name_en,
                name_sw=value.name_sw,
                unit=value.unit,
                barcode=value.barcode,
                sell_price_cents=value.sell_price_cents,
                reorder_level=value.reorder_level,
                creation_digest=digest,
            )
    except IntegrityError as exc:
        cause = exc.__cause__
        if not isinstance(cause, UniqueViolation) or cause.diag.constraint_name not in (
            "catalog_product_pkey",
            "catalog_shop_barcode",
        ):
            raise
        if not Product.objects.filter(
            pk=value.id, shop_id=shop_id, creation_digest=digest
        ).exists():
            raise RequestConflict from None
    return value.id
