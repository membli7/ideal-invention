"""Owner refunds with an explicit, immutable decision on stock restoration."""

from decimal import Decimal
from uuid import UUID

from django.db import IntegrityError
from django.db.models import Sum
from psycopg.errors import CheckViolation, UniqueViolation

from accounts.models import User
from ledger.models import JournalRecord
from purchases.locking import lock_stock
from purchases.models import StockMovement
from purchases.valuation import quantity_thousandths
from shops.creation import RequestConflict
from shops.models import Membership
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .models import ItemReturn, SaleLine
from .restock import plan_restock
from .returns import allocate_return, plan_credit_return
from .snapshots import locked_snapshots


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
    return _record(
        user, shop_id, key, line_id, quantity, cash=cash, mpesa=mpesa, resalable=False
    )


def record_resalable_return(
    user: User,
    shop_id: UUID,
    key: UUID,
    line_id: UUID,
    quantity: Decimal,
    *,
    cash: int = 0,
    mpesa: int = 0,
) -> UUID:
    return _record(
        user, shop_id, key, line_id, quantity, cash=cash, mpesa=mpesa, resalable=True
    )


def record_credit_return(
    user: User,
    shop_id: UUID,
    key: UUID,
    line_id: UUID,
    quantity: Decimal,
    *,
    resalable: bool,
    cash: int,
    mpesa: int,
    reduction: int,
) -> UUID:
    """The supplied debt reduction must match the locked receipt exactly."""
    if (
        type(reduction) is not int
        or not 0 <= reduction < 2**63
        or type(resalable) is not bool
    ):
        raise ValueError
    return _record(
        user,
        shop_id,
        key,
        line_id,
        quantity,
        cash=cash,
        mpesa=mpesa,
        resalable=resalable,
        reduction=reduction,
    )


def _record(
    user: User,
    shop_id: UUID,
    key: UUID,
    line_id: UUID,
    quantity: Decimal,
    *,
    resalable: bool,
    reduction: int | None = None,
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
                previous.resalable,
                previous.actor_id,
                previous.line_id,
                previous.quantity,
                previous.cash_cents,
                previous.mpesa_cents,
                previous.debt_cents if previous.debt_id is not None else None,
            ) != (resalable, actor.pk, line_id, quantity, cash, mpesa, reduction):
                raise RequestConflict
            return key
        line = (
            SaleLine.objects.filter(shop_id=shop_id, pk=line_id, sale__shop_id=shop_id)
            .select_related("sale")
            .defer("sale__items", "sale__receipt_lines")
            .first()
        )
        if line is None:
            raise ShopNotVisible
        sale = line.sale
        if bool(sale.credit_cents) != (reduction is not None):
            raise RequestConflict
        prior = returns.filter(line_id=line_id).aggregate(
            total=Sum("quantity", default=Decimal(0))
        )
        share = allocate_return(
            line.quantity, line.revenue_cents, line.cost_cents, prior["total"], quantity
        )
        if reduction is not None:
            used = returns.filter(debt_id=sale.pk).aggregate(
                debt=Sum("debt_cents", default=0),
                cash=Sum("cash_cents", default=0),
                mpesa=Sum("mpesa_cents", default=0),
            )
            settlement = plan_credit_return(
                share.refund_cents,
                outstanding=sale.credit_cents - used["debt"],
                cash_left=sale.cash_cents - used["cash"],
                mpesa_left=sale.mpesa_cents - used["mpesa"],
                cash=cash,
                mpesa=mpesa,
            )
            if settlement.debt_reduction != reduction:
                raise ValueError
        elif share.refund_cents != cash + mpesa:
            raise ValueError
        plan = None
        if resalable:
            snapshot = locked_snapshots(actor, {line.product_id})[line.product_id]
            if snapshot.unit != line.unit:
                raise RequestConflict
            plan = plan_restock(
                snapshot.before,
                line.quantity,
                line.cost_cents,
                prior["total"],
                quantity,
            )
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
                debt_id=sale.pk if reduction is not None else None,
                debt_cents=reduction if reduction is not None else 0,
                resalable=resalable,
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
        if plan is not None:
            move = StockMovement.objects.get(
                shop_id=shop_id, product_id=line.product_id, item_return_id=key
            )
            if (
                move.after_quantity,
                move.after_cents,
                move.shortfall,
                move.reconcile_cents,
            ) != (
                plan.after.quantity,
                plan.after.value_cents,
                plan.shortfall,
                plan.reconcile_cents,
            ):
                raise IntegrityError("Return valuation mismatch")
    return key


def return_receipt_item(
    user: User,
    shop_id: UUID,
    key: UUID,
    sale_id: UUID,
    product_id: UUID,
    quantity: Decimal,
    *,
    disposition: object,
    cash: int,
    mpesa: int,
    reduction: int | None = None,
) -> UUID:
    """An original receipt uniquely identifies a line by product within the shop."""
    if disposition == "resalable":
        operation = record_resalable_return
    elif disposition == "discarded":
        operation = record_discarded_return
    else:
        raise ValueError
    # Sale lines are immutable. Recheck the actor under lock when posting.
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER):
        line = SaleLine.objects.filter(
            shop_id=shop_id, sale_id=sale_id, product_id=product_id
        ).first()
        if line is None:
            raise ShopNotVisible
    if reduction is not None:
        return record_credit_return(
            user,
            shop_id,
            key,
            line.id,
            quantity,
            resalable=disposition == "resalable",
            cash=cash,
            mpesa=mpesa,
            reduction=reduction,
        )
    return operation(user, shop_id, key, line.id, quantity, cash=cash, mpesa=mpesa)
