"""Current stock per active product. Quantities and cents travel as strings."""

from decimal import Decimal
from uuid import UUID

from django.core import signing
from django.db.models import DecimalField, F, Func, OuterRef, Subquery
from django.db.models.functions import Coalesce

from accounts.models import User
from catalog.models import Product
from shops.models import Membership
from shops.permissions import Action
from shops.scope import shop_scope

from .models import StockMovement

PAGE_SIZE = 50


def _thousandths(value: Decimal) -> str:
    numerator, denominator = value.as_integer_ratio()
    return str(numerator * 1000 // denominator)


def stock_page(
    user: User, shop_id: UUID, *, low: bool, cursor: str | None
) -> dict[str, object]:
    action = Action.VIEW_COST if low else Action.VIEW_SHOP
    with shop_scope(user, shop_id, action) as actor:
        owner = actor.role == Membership.Role.OWNER
        signer = signing.Signer(
            salt=f"stock.page.{shop_id}.{actor.pk}.{actor.access_version}.{actor.role}.{low}"
        )
        products = Product.objects.filter(shop_id=shop_id, is_archived=False)
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                products = products.filter(pk__gt=UUID(signer.unsign(cursor)))
            except signing.BadSignature:
                raise ValueError from None
        fields = ("id", "name_en", "name_sw", "unit", "sell_price_cents")
        if owner:
            latest = StockMovement.objects.filter(
                shop_id=shop_id, product_id=OuterRef("pk")
            ).order_by("-sequence")
            rows = products.values(*fields, "reorder_level").annotate(
                quantity=Coalesce(
                    Subquery(latest.values("after_quantity")[:1]), Decimal(0)
                ),
                sequence=Subquery(latest.values("sequence")[:1]),
                cents=Subquery(latest.values("after_cents")[:1]),
            )
            if low:
                rows = rows.filter(quantity__lte=F("reorder_level"))
        else:
            rows = products.values(*fields).annotate(
                quantity=Coalesce(
                    Func(
                        F("pk"),
                        function="public.attendant_quantity",
                        output_field=DecimalField(max_digits=16, decimal_places=3),
                    ),
                    Decimal(0),
                )
            )
        page = list(rows.order_by("id")[: PAGE_SIZE + 1])
        result = []
        for row in page[:PAGE_SIZE]:
            entry: dict[str, object] = {
                "id": str(row["id"]),
                "name_en": row["name_en"],
                "name_sw": row["name_sw"],
                "unit": row["unit"],
                "sell_price_cents": str(row["sell_price_cents"]),
                "quantity_thousandths": _thousandths(row["quantity"]),
                "negative": row["quantity"] < 0,
            }
            if owner:
                value = 0 if row["sequence"] is None else row["cents"]
                entry.update(
                    sequence=str(row["sequence"] or 0),
                    reorder_thousandths=_thousandths(row["reorder_level"]),
                    value_cents=None if value is None else str(value),
                )
            result.append(entry)
        return {
            "stock": result,
            "next": signer.sign(str(page[PAGE_SIZE - 1]["id"]))
            if len(page) > PAGE_SIZE
            else None,
        }
