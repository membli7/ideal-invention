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

    def share(cents: int) -> int:
        if type(cents) is not int or not 0 <= cents < 2**63:
            raise ValueError
        # Subtract cumulative allocations so repeated tiny refunds cannot
        # consume extra cents and the final return absorbs the remainder.
        return rounded_ratio(cents, end, total) - rounded_ratio(cents, start, total)

    return ReturnShare(
        share(revenue_cents),
        None if cost_cents is None else share(cost_cents),
        Decimal(f"{total - end}e-3"),
    )
