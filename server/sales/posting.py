"""Apply one canonical basket atomically, without exposing valuation to staff."""

from uuid import UUID

from django.db import IntegrityError
from psycopg.errors import CheckViolation, UniqueViolation

from accounts.models import User
from customers.credit import resolve_customer
from purchases.locking import lock_stock
from purchases.valuation import quantity_thousandths
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .basket import parse_basket, price_basket
from .models import Sale
from .snapshots import locked_snapshots


def record_items(
    user: User,
    shop_id: UUID,
    key: UUID,
    raw: object,
    *,
    cash: int = 0,
    mpesa: int = 0,
    credit: int = 0,
    customer_id: UUID | None = None,
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or type(cash) is not int
        or type(mpesa) is not int
        or type(credit) is not int
        or min(cash, mpesa, credit) < 0
        or not 0 < cash + mpesa + credit < 2**63
        or (credit > 0) != (customer_id is not None)
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.RECORD_SALE) as actor:
        items = parse_basket(raw, actor.role)
        payload = [
            {
                "product_id": str(i.product_id),
                "unit": i.unit,
                "quantity_thousandths": str(quantity_thousandths(i.quantity)),
                "discount_cents": str(i.discount_cents),
            }
            for i in items
        ]
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
            or not Membership.objects.filter(
                shop_id=shop_id,
                pk=actor.pk,
                is_active=True,
                role=actor.role,
                access_version=actor.access_version,
            ).exists()
        ):
            raise ShopNotVisible
        if customer_id is not None:
            resolve_customer(actor, customer_id)
        lock_stock(shop_id)
        previous = Sale.objects.filter(shop_id=shop_id, pk=key).first()
        if previous:
            if (
                previous.actor_id,
                previous.items,
                previous.cash_cents,
                previous.mpesa_cents,
                previous.credit_cents,
                previous.customer_id,
            ) != (actor.pk, payload, cash, mpesa, credit, customer_id):
                raise RequestConflict
            return key
        if actor.role == Membership.Role.OWNER:
            snapshots = locked_snapshots(actor, {i.product_id for i in items})
            price_basket(
                items,
                snapshots,
                actor.role,
                cash=cash,
                mpesa=mpesa,
                credit=credit,
                customer_id=customer_id,
            )
        try:
            Sale.objects.create(
                id=key,
                shop_id=shop_id,
                actor=actor,
                items=payload,
                cash_cents=cash,
                mpesa_cents=mpesa,
                credit_cents=credit,
                customer_id=customer_id,
            )
        except IntegrityError as exc:
            cause = exc.__cause__
            if isinstance(cause, UniqueViolation):
                raise RequestConflict from None
            if isinstance(cause, CheckViolation):
                match cause.diag.constraint_name:
                    case "sale_product":
                        raise ShopNotVisible from None
                    case "sale_unit":
                        raise RequestConflict from None
                    case "sale_tender" | "sale_line_bounds" | "stock_bounds":
                        raise ValueError from None
            raise
    return key
