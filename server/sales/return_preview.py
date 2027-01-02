"""Read a credit return estimate without reserving stock or changing a debt."""

from decimal import Decimal
from uuid import UUID

from django.db.models import Q, Sum

from accounts.models import User
from purchases.valuation import quantity_thousandths
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import ItemReturn, SaleLine
from .returns import allocate_return, credit_refund_limits


def preview_credit_return(
    user: User, shop_id: UUID, sale_id: UUID, product_id: UUID, quantity: Decimal
) -> dict[str, str]:
    if sale_id.version != 4 or product_id.version != 4:
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER):
        # Original sale values are immutable. Read all changing amounts in
        # one statement so a concurrent return cannot split the snapshot.
        line = (
            SaleLine.objects.filter(
                shop_id=shop_id,
                sale_id=sale_id,
                product_id=product_id,
                sale__shop_id=shop_id,
                sale__credit_cents__gt=0,
            )
            .values(
                "pk",
                "quantity",
                "revenue_cents",
                "sale__credit_cents",
                "sale__cash_cents",
                "sale__mpesa_cents",
            )
            .first()
        )
        if line is None:
            raise ShopNotVisible
        used = ItemReturn.objects.filter(shop_id=shop_id, debt_id=sale_id).aggregate(
            prior=Sum("quantity", filter=Q(line_id=line["pk"]), default=Decimal(0)),
            debt=Sum("debt_cents", default=0),
            cash=Sum("cash_cents", default=0),
            mpesa=Sum("mpesa_cents", default=0),
        )
        share = allocate_return(
            line["quantity"], line["revenue_cents"], None, used["prior"], quantity
        )
        limits = credit_refund_limits(
            share.refund_cents,
            outstanding=line["sale__credit_cents"] - used["debt"],
            cash_left=line["sale__cash_cents"] - used["cash"],
            mpesa_left=line["sale__mpesa_cents"] - used["mpesa"],
        )
        return {
            "sale_id": str(sale_id),
            "product_id": str(product_id),
            "quantity_thousandths": str(quantity_thousandths(quantity)),
            "debt_reduction_cents": str(limits.reduction),
            "refund_cents": str(limits.payout),
            "cash_limit_cents": str(limits.cash),
            "mpesa_limit_cents": str(limits.mpesa),
        }
