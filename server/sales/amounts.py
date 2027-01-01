"""Record an amount sale and its journal in one transaction."""

from uuid import UUID

from django.db import IntegrityError, transaction
from psycopg.errors import UniqueViolation

from accounts.models import User
from customers.credit import resolve_customer
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import AmountSaleRecord
from .payment import settle
from .pricing import amount_sale


def record_amount(
    user: User,
    shop_id: UUID,
    key: UUID,
    cents: int,
    *,
    cash: int = 0,
    mpesa: int = 0,
    credit: int = 0,
    customer_id: UUID | None = None,
) -> UUID:
    if not isinstance(key, UUID) or key.version != 4:
        raise ValueError
    with shop_scope(user, shop_id, Action.RECORD_SALE) as actor:
        # Serialize with staff changes, then recheck access under that lock.
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
        ):
            raise ShopNotVisible
        if not Membership.objects.filter(
            pk=actor.pk,
            shop_id=shop_id,
            is_active=True,
            access_version=actor.access_version,
        ).exists():
            raise ShopNotVisible
        tender = settle(
            (amount_sale(cents),),
            actor.role,
            cash=cash,
            mpesa=mpesa,
            credit=credit,
            customer_id=customer_id,
        )
        if tender.customer_id is not None:
            resolve_customer(actor, tender.customer_id)
        sale = AmountSaleRecord(
            id=key,
            shop_id=shop_id,
            actor=actor,
            unitemised_cents=tender.unitemised_cents,
            cash_cents=tender.cash_cents,
            mpesa_cents=tender.mpesa_cents,
            credit_cents=tender.credit_cents,
            customer_id=tender.customer_id,
        )
        try:
            with transaction.atomic():
                sale.save(force_insert=True)
        except IntegrityError as exc:
            if not isinstance(exc.__cause__, UniqueViolation):
                raise
            if not AmountSaleRecord.objects.filter(
                pk=key,
                shop_id=shop_id,
                actor=actor,
                unitemised_cents=cents,
                cash_cents=cash,
                mpesa_cents=mpesa,
                credit_cents=credit,
                customer_id=customer_id,
            ).exists():
                raise RequestConflict from None
    return key
