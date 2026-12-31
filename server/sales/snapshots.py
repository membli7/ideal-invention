"""Owner-only stock values for item sales inside an active shop transaction."""

from decimal import Decimal
from uuid import UUID

from django.db import connection

from catalog.models import Product
from purchases.locking import lock_stock
from purchases.models import StockMovement
from purchases.valuation import Stock
from shops.models import Membership
from shops.scope import ShopNotVisible

from .basket import MAX_ITEMS, Snapshot


def locked_snapshots(actor: Membership, products: set[UUID]) -> dict[UUID, Snapshot]:
    """Keep the stock lock through the caller's posting transaction."""
    shop = actor.shop_id
    if (
        not connection.in_atomic_block
        or actor.role != Membership.Role.OWNER
        or not Membership.objects.filter(
            pk=actor.pk, shop_id=shop, role=Membership.Role.OWNER, is_active=True
        ).exists()
    ):
        raise PermissionError
    if not 1 <= len(products) <= MAX_ITEMS:
        raise ValueError
    lock_stock(shop)
    catalog = list(
        Product.objects.filter(
            shop_id=shop, pk__in=products, is_archived=False
        ).values_list("pk", "unit", "sell_price_cents")
    )
    if len(catalog) != len(products):
        raise ShopNotVisible

    rows = StockMovement.objects.filter(shop_id=shop, product_id__in=products).order_by(
        "product_id", "-sequence"
    )
    balances = {
        m.product_id: Stock(m.after_quantity, m.after_cents)
        for m in rows.distinct("product_id")
    }
    depleted = [pk for pk, balance in balances.items() if balance.quantity <= 0]
    # An undone purchase cannot set the basis for a later sale.
    valid = rows.filter(
        product_id__in=depleted,
        after_quantity__gt=0,
        after_cents__isnull=False,
        reversed_by__isnull=True,
    )
    last = {
        m.product_id: Stock(m.after_quantity, m.after_cents)
        for m in valid.distinct("product_id")
    }
    empty = Stock(Decimal(0), 0)
    return {
        pk: Snapshot(unit, price, balances.get(pk, empty), last.get(pk))
        for pk, unit, price in catalog
    }
