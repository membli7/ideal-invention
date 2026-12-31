"""Submit immutable edits and archives without granting direct product updates."""

from collections.abc import Mapping
from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import CheckViolation, RestrictViolation, UniqueViolation

from accounts.models import User
from purchases.locking import lock_stock
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .inputs import ProductInput, parse_digits, parse_product
from .models import Product, ProductChange


def _fields(row: ProductInput | Product | ProductChange) -> tuple[object, ...]:
    return (
        row.name_en,
        row.name_sw,
        row.unit,
        row.barcode,
        row.sell_price_cents,
        row.reorder_level,
    )


def change_product(
    user: User,
    shop_id: UUID,
    product_id: UUID,
    data: Mapping[str, object],
    *,
    archive: bool = False,
) -> int:
    payload = dict(data)
    version = parse_digits(payload.pop("version", None))
    raw = payload.get("request_id")
    if (
        not 1 <= version < 9007199254740991
        or not isinstance(raw, str)
        or len(raw) != 36
    ):
        raise ValueError
    key = UUID(raw)
    if (
        key.version != 4
        or str(key) != raw
        or (archive and payload.keys() != {"request_id"})
    ):
        raise ValueError
    values = None if archive else parse_product(payload)
    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS) as actor:
        # Serialize retries for an actor. The database also compares versions
        # for simultaneous changes by different owners.
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
        ):
            raise PermissionError
        # Sale snapshots and catalog edits must agree on the unit and price.
        lock_stock(shop_id)
        row = Product.objects.filter(shop_id=shop_id, pk=product_id).first()
        if row is None:
            raise ShopNotVisible
        prior = ProductChange.objects.filter(
            shop_id=shop_id, actor=actor, request_id=key
        ).first()
        if prior is not None:
            if (
                prior.product_id != product_id
                or prior.base_version != version
                or prior.archive != archive
                or (values is not None and _fields(prior) != _fields(values))
            ):
                raise RequestConflict
            return version + 1
        if row.version != version or row.is_archived:
            raise RequestConflict
        source = row if values is None else values
        try:
            ProductChange.objects.create(
                shop_id=shop_id,
                actor=actor,
                product_id=product_id,
                request_id=key,
                base_version=version,
                archive=archive,
                name_en=source.name_en,
                name_sw=source.name_sw,
                unit=source.unit,
                barcode=source.barcode,
                sell_price_cents=source.sell_price_cents,
                reorder_level=source.reorder_level,
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if isinstance(
                cause, (CheckViolation, RestrictViolation, UniqueViolation)
            ) and cause.diag.constraint_name in (
                "catalog_current_version",
                "movement_product_unit",
                "catalog_shop_barcode",
            ):
                raise RequestConflict from None
            raise
        return version + 1
