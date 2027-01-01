"""Bilingual seller receipts without private valuation, staff or account data."""

from uuid import UUID

from accounts.models import User
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import AmountSaleRecord, Sale


def receipt(user: User, shop: UUID, key: UUID) -> dict[str, object]:
    if not isinstance(key, UUID) or key.version != 4:
        raise ValueError
    with shop_scope(user, shop, Action.RECORD_SALE) as actor:
        items = Sale.objects.filter(shop_id=shop, pk=key)
        amounts = AmountSaleRecord.objects.filter(shop_id=shop, pk=key)
        if actor.role != Membership.Role.OWNER:
            items = items.filter(actor_id=actor.pk)
            amounts = amounts.filter(actor_id=actor.pk)
        sale = items.first()
        row = sale or amounts.first()
        if row is None:
            raise ShopNotVisible
        credit = row.credit_cents
        kind = "amount" if sale is None else ("item_credit" if credit else "items")
        return {
            "id": str(row.pk),
            "kind": kind,
            "sold_at": row.created_at.isoformat(),
            "lines": sale.receipt_lines if sale else [],
            "cash_cents": str(row.cash_cents),
            "mpesa_cents": str(row.mpesa_cents),
            "total_cents": str(row.cash_cents + row.mpesa_cents + credit),
            **({"credit_cents": str(credit)} if credit else {}),
        }
