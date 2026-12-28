"""Django signatures are scoped to the requesting account and catalog row."""

from uuid import UUID

from django.core.signing import BadSignature, TimestampSigner

from accounts.models import User
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import ProductPhoto


def read_photo(
    user: User, shop_id: UUID, product_id: UUID, ticket: str | None
) -> bytes | str:
    signer = TimestampSigner(salt=f"catalog.photo.{user.pk}.{shop_id}.{product_id}")
    with shop_scope(user, shop_id, Action.VIEW_SHOP):
        photos = ProductPhoto.objects.filter(
            shop_id=shop_id, product_id=product_id, jpeg__isnull=False
        )
        if ticket is None:
            row = photos.only("id").first()
            if row is None:
                raise ShopNotVisible
            return signer.sign(str(row.id))
        if not ticket.isascii() or not 1 <= len(ticket) <= 160:
            raise ShopNotVisible
        try:
            identifier = UUID(signer.unsign(ticket, max_age=60))
        except (BadSignature, ValueError):
            raise ShopNotVisible from None
        row = photos.only("jpeg").filter(pk=identifier).first()
        if row is None or row.jpeg is None:
            raise ShopNotVisible
        return bytes(row.jpeg)
