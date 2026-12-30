"""Owner purchase recovery. Never infer receipt state from a local draft."""

from uuid import UUID

from django.core import signing
from django.db.models import Q

from accounts.models import User
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Purchase, PurchaseLine

_PAGE_SIZE = 5


def purchase_history(
    user: User, shop_id: UUID, cursor: str | None
) -> dict[str, object]:
    with shop_scope(user, shop_id, Action.MANAGE_PURCHASES) as actor:
        signer = signing.Signer(
            salt=f"purchases.history.{shop_id}.{actor.pk}.{actor.access_version}"
        )
        orders = Purchase.objects.filter(shop_id=shop_id)
        if cursor is not None:
            if not 1 <= len(cursor) <= 512 or not cursor.isascii():
                raise ValueError
            try:
                key = UUID(signer.unsign(cursor))
                stamp = orders.only("created_at").get(pk=key).created_at
            except (signing.BadSignature, Purchase.DoesNotExist):
                raise ValueError from None
            orders = orders.filter(
                Q(created_at__lt=stamp) | Q(created_at=stamp, pk__lt=key)
            )
        # Fetch all mutable status indicators in the same database snapshot.
        rows = list(
            orders.order_by("-created_at", "-pk").values(
                "id",
                "created_at",
                "supplier__name",
                "total_cents",
                "line_count",
                "stockreceipt__id",
                "stockreceipt__stockreversal__id",
                "deliveryassignment__id",
            )[: _PAGE_SIZE + 1]
        )
        page = rows[:_PAGE_SIZE]
        lines: dict[UUID, list[dict[str, str]]] = {row["id"]: [] for row in page}
        for line in (
            PurchaseLine.objects.filter(
                shop_id=shop_id,
                purchase_id__in=list(lines),
                product__shop_id=shop_id,
            )
            .select_related("product")
            .order_by("purchase_id", "position")
        ):
            numerator, denominator = line.quantity.as_integer_ratio()
            lines[line.purchase_id].append(
                {
                    "product_id": str(line.product_id),
                    "name_en": line.product.name_en,
                    "name_sw": line.product.name_sw,
                    "unit": line.unit,
                    "quantity_thousandths": str(numerator * 1000 // denominator),
                    "cost_cents": str(line.cost_cents),
                }
            )
        if any(len(lines[row["id"]]) != row["line_count"] for row in page):
            raise ValueError
        return {
            "purchases": [
                {
                    "id": str(row["id"]),
                    "created_at": row["created_at"].isoformat().replace("+00:00", "Z"),
                    "supplier": row["supplier__name"],
                    "total_cents": str(row["total_cents"]),
                    "lines": lines[row["id"]],
                    "assignment_id": row["deliveryassignment__id"],
                    "receipt_id": row["stockreceipt__id"],
                    "reversed": row["stockreceipt__stockreversal__id"] is not None,
                }
                for row in page
            ],
            "next": signer.sign(str(page[-1]["id"]))
            if len(rows) > _PAGE_SIZE
            else None,
        }
