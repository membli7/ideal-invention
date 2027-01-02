"""Allocate partial returns against a sale's original line, never today's price."""

from dataclasses import dataclass
from decimal import Decimal

from purchases.valuation import quantity_thousandths, rounded_ratio


@dataclass(frozen=True, slots=True)
class ReturnShare:
    refund_cents: int
    cost_cents: int | None
    remaining: Decimal


def allocate_return(
    sold: Decimal,
    revenue_cents: int,
    cost_cents: int | None,
    already_returned: Decimal,
    quantity: Decimal,
) -> ReturnShare:
    """Call with the locked sale line and the sum of prior accepted returns."""
    total = quantity_thousandths(sold)
    start = quantity_thousandths(already_returned)
    end = start + quantity_thousandths(quantity)
    if not 0 <= start < end <= total:
        raise ValueError

    return ReturnShare(
        allocated_cents(revenue_cents, total, start, end),
        None if cost_cents is None else allocated_cents(cost_cents, total, start, end),
        Decimal(f"{total - end}e-3"),
    )


def allocated_cents(cents: int, total: int, start: int, end: int) -> int:
    """Allocate an interval in original units, without re-rounding its parts."""
    if (
        type(cents) is not int
        or not 0 <= cents < 2**63
        or not 0 <= start < end <= total
    ):
        raise ValueError
    return rounded_ratio(cents, end, total) - rounded_ratio(cents, start, total)


@dataclass(frozen=True, slots=True)
class CreditReturnPlan:
    debt_reduction: int
    cash: int
    mpesa: int

    @property
    def money_out(self) -> int:
        return self.cash + self.mpesa


def plan_credit_return(
    refund: int,
    *,
    outstanding: int,
    cash_left: int,
    mpesa_left: int,
    cash: int,
    mpesa: int,
) -> CreditReturnPlan:
    """Use the allocated line share and remaining balances of one locked sale.

    The owner records the actual money returned. Only the server can
    supply the outstanding debt and unrefunded tender limits.
    """
    values = (refund, outstanding, cash_left, mpesa_left, cash, mpesa)
    if any(type(value) is not int or not 0 <= value < 2**63 for value in values):
        raise ValueError
    if outstanding + cash_left + mpesa_left >= 2**63:
        raise ValueError
    reduction = min(outstanding, refund)
    if cash > cash_left or mpesa > mpesa_left or cash + mpesa != refund - reduction:
        raise ValueError
    return CreditReturnPlan(reduction, cash, mpesa)
