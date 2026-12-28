"""Keep the native decoder outside the transaction. Recheck before writing."""

from hashlib import sha256
from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import CheckViolation

from accounts.models import User
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import Product, ProductPhoto
from .photo import MAX_UPLOAD, InvalidPhoto, prepare_photo


def save_photo(
    user: User, shop_id: UUID, product_id: UUID, key: UUID, version: int, data: bytes
) -> UUID:
    if (
        key.version != 4
        or type(version) is not int
        or not 1 <= version < 9007199254740991
    ):
        raise ValueError
    if len(data) > MAX_UPLOAD:
        raise InvalidPhoto
    digest = sha256(data).hexdigest()

    def replay(actor: Membership) -> UUID | None:
        prior = (
            ProductPhoto.objects.filter(shop_id=shop_id, actor=actor, request_id=key)
            .defer("jpeg")
            .first()
        )
        if prior is not None:
            if (
                prior.product_id != product_id
                or prior.base_version != version
                or prior.digest != digest
            ):
                raise RequestConflict
            return prior.id
        return None

    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS) as actor:
        if not Product.objects.filter(shop_id=shop_id, pk=product_id).exists():
            raise ShopNotVisible
        if (saved := replay(actor)) is not None:
            return saved

    jpeg = prepare_photo(data)
    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS) as actor:
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
        ):
            raise PermissionError
        if (saved := replay(actor)) is not None:
            return saved
        try:
            row = ProductPhoto.objects.create(
                shop_id=shop_id,
                actor=actor,
                request_id=key,
                product_id=product_id,
                base_version=version,
                digest=digest,
                jpeg=jpeg,
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if (
                isinstance(cause, CheckViolation)
                and cause.diag.constraint_name == "catalog_photo_current"
            ):
                raise RequestConflict from None
            raise
        return row.id
