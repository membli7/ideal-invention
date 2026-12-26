from uuid import UUID

from django.core import signing

from accounts.models import User

from .scope import my_shops

PAGE_SIZE = 50


def list_shops(user: User, cursor: str | None) -> dict[str, object]:
    signer = signing.Signer(salt=f"shops.list.{user.pk}")
    after = None
    if cursor is not None:
        if not 1 <= len(cursor) <= 512 or not cursor.isascii():
            raise ValueError
        try:
            after = UUID(signer.unsign(cursor))
        except signing.BadSignature:
            raise ValueError from None
    shops = my_shops(user, after=after, limit=PAGE_SIZE + 1)
    return {
        "shops": [{"id": str(s.pk), "name": s.name} for s in shops[:PAGE_SIZE]],
        "next": signer.sign(str(shops[PAGE_SIZE - 1].pk))
        if len(shops) > PAGE_SIZE
        else None,
    }
