"""Owner refunds for goods that cannot be resold. Never restock those goods."""

from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError
from django.db.models import Sum
from psycopg.errors import CheckViolation, UniqueViolation

from accounts.models import User
from ledger.models import JournalRecord
from purchases.locking import lock_stock
from purchases.valuation import quantity_thousandths
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import ItemReturn, SaleLine
from .returns import allocate_return


def record_discarded_return(
    user: User,
    shop_id: UUID,
    key: UUID,
    line_id: UUID,
    quantity: Decimal,
    *,
    cash: int = 0,
    mpesa: int = 0,
) -> UUID:
    if (
        not isinstance(key, UUID)
        or key.version != 4
        or not isinstance(line_id, UUID)
        or line_id.version != 4
        or quantity_thousandths(quantity) <= 0
        or type(cash) is not int
        or type(mpesa) is not int
        or min(cash, mpesa) < 0
        or cash + mpesa >= 2**63
    ):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER) as actor:
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
            or not Membership.objects.filter(
                shop_id=shop_id,
                pk=actor.pk,
                is_active=True,
                role=Membership.Role.OWNER,
                access_version=actor.access_version,
            ).exists()
        ):
            raise ShopNotVisible
        lock_stock(shop_id)
        returns = ItemReturn.objects.filter(shop_id=shop_id)
        previous = returns.filter(pk=key).first()
        if previous:
            if (
                previous.actor_id,
                previous.line_id,
                previous.quantity,
                previous.cash_cents,
                previous.mpesa_cents,
            ) != (actor.pk, line_id, quantity, cash, mpesa):
                raise RequestConflict
            return key
        line = SaleLine.objects.filter(shop_id=shop_id, pk=line_id).first()
        if line is None:
            raise ShopNotVisible
        prior = returns.filter(line_id=line_id).aggregate(
            total=Sum("quantity", default=Decimal(0))
        )
        share = allocate_return(
            line.quantity, line.revenue_cents, line.cost_cents, prior["total"], quantity
        )
        if share.refund_cents != cash + mpesa:
            raise ValueError
        # Positive refunds reserve the key through the journal primary key.
        if (
            not share.refund_cents
            and JournalRecord.objects.filter(shop_id=shop_id, pk=key).exists()
        ):
            raise RequestConflict
        try:
            ItemReturn.objects.create(
                id=key,
                shop_id=shop_id,
                actor=actor,
                line=line,
                quantity=quantity,
                cash_cents=cash,
                mpesa_cents=mpesa,
                cost_cents=share.cost_cents,
            )
        except IntegrityError as exc:
            if isinstance(exc.__cause__, UniqueViolation):
                raise RequestConflict from None
            if (
                isinstance(exc.__cause__, CheckViolation)
                and exc.__cause__.diag.constraint_name == "return_tender"
            ):
                raise ValueError from None
            raise
    return key
