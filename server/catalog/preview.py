"""An owner may check a file against codes reserved in one shop."""

from uuid import UUID

from django.views.decorators.debug import sensitive_variables

from accounts.models import User
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Product
from .product_csv import preview_rows


@sensitive_variables()
def preview_import(user: User, shop_id: UUID, body: bytes) -> list[dict[str, object]]:
    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS):
        rows = preview_rows(body)
        codes = {r.fields["barcode"] for r in rows if r.fields.get("barcode")}
        taken = set(
            Product.objects.filter(shop_id=shop_id, barcode__in=codes).values_list(
                "barcode", flat=True
            )
        )
        result: list[dict[str, object]] = []
        for row in rows:
            error = row.error
            if row.fields.get("barcode") in taken:
                error = "barcode_taken"
            if error:
                result.append({"line": row.line, "error": error})
            else:
                result.append({"line": row.line, "fields": row.fields})
        return result
