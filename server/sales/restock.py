"""Plan stock restoration from an original sale, including negative stock."""

from dataclasses import dataclass
from decimal import Decimal

from purchases.valuation import Stock, quantity_thousandths

from .returns import allocated_cents


@dataclass(frozen=True, slots=True)
class Restock:
    after: Stock
    reversed_cost_cents: int | None
    shortfall: Decimal
    reconcile_cents: int | None


def plan_restock(
    before: Stock,
    sold: Decimal,
    cost_cents: int | None,
    already_returned: Decimal,
    quantity: Decimal,
) -> Restock:
    """Count all previous returns, including those that were not resalable."""
    total = quantity_thousandths(sold)
    start = quantity_thousandths(already_returned)
    added = quantity_thousandths(quantity)
    end = start + added
    if not 0 <= start < end <= total:
        raise ValueError
    opening = quantity_thousandths(before.quantity)
    closing = opening + added
    covered = min(added, max(0, -opening))

    # Split at zero on the original line. Dividing a rounded partial cost
    # again can change the value on hand by a cent across separate requests.
    cost = None
    reconcile: int | None = 0
    value: int | None = 0 if closing == 0 else None
    if cost_cents is not None:
        cost = allocated_cents(cost_cents, total, start, end)
        if covered:
            reconcile = allocated_cents(cost_cents, total, start, start + covered)
            if closing > 0:
                value = cost - reconcile
        elif before.value_cents is not None:
            value = before.value_cents + cost
    elif covered:
        reconcile = None
    return Restock(
        Stock(Decimal(f"{closing}e-3"), value),
        cost,
        Decimal(f"{covered}e-3"),
        reconcile,
    )
