"""Search one selected shop without returning private product metadata."""

import json
import re
from uuid import UUID

from django.core import signing
from django.db.models import Q

from accounts.models import User
from shops.models import Membership
from shops.permissions import Action, allows
from shops.scope import shop_scope

from .models import Product

PAGE_SIZE = 50


def _summary(row: Product, *, owner: bool) -> dict[str, object]:
    data: dict[str, object] = {
        "id": str(row.pk),
        "name_en": row.name_en,
        "name_sw": row.name_sw,
        "unit": row.unit,
        "barcode": row.barcode or "",
        "sell_price_cents": str(row.sell_price_cents),
    }
    if owner:
        data["version"] = row.version
        numerator, denominator = row.reorder_level.as_integer_ratio()
        data["reorder_thousandths"] = str(numerator * 1000 // denominator)
    return data


def list_products(
    user: User,
    shop_id: UUID,
    *,
    term: str | None,
    barcode: str | None,
    archived: bool,
    cursor: str | None,
) -> tuple[dict[str, object], bool]:
    if term is not None and (
        not 1 <= len(term) <= 120
        or not term.isprintable()
        or term.strip() != term
        or barcode is not None
    ):
        raise ValueError
    if barcode is not None and not re.fullmatch(r"[!-~]{1,128}", barcode):
        raise ValueError
    action = Action.MANAGE_PRODUCTS if archived else Action.VIEW_SHOP
    with shop_scope(user, shop_id, action) as member:
        owner = member.role == Membership.Role.OWNER
        query = Product.objects.filter(shop_id=shop_id, is_archived=archived).defer(
            "creation_digest"
        )
        if not owner:
            query = query.defer("reorder_level")
        if term is not None:
            query = query.filter(
                Q(name_en__icontains=term) | Q(name_sw__icontains=term)
            )
        if barcode is not None:
            query = query.filter(barcode=barcode)
        scope = json.dumps(
            [str(member.pk), str(shop_id), member.role, term, barcode, archived]
        )
        signer = signing.Signer(salt="catalog.page." + scope)
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                after = UUID(signer.unsign(cursor))
            except signing.BadSignature:
                raise ValueError from None
            query = query.filter(pk__gt=after)
        rows = list(query.order_by("pk")[: PAGE_SIZE + 1])
        return {
            "products": [_summary(row, owner=owner) for row in rows[:PAGE_SIZE]],
            "next": signer.sign(str(rows[PAGE_SIZE - 1].pk))
            if len(rows) > PAGE_SIZE
            else None,
        }, allows(member.role, Action.MANAGE_PRODUCTS)
