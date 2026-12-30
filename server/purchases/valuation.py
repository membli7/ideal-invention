"""Exact receipt valuation. Purchase prices are extended line costs in KES cents."""

from dataclasses import dataclass
from decimal import Decimal

from catalog.models import MAX_QUANTITY


def quantity_thousandths(quantity: Decimal) -> int:
    if (
        not isinstance(quantity, Decimal)
        or not quantity.is_finite()
        or quantity.copy_abs() > MAX_QUANTITY
    ):
        raise ValueError
    exponent = quantity.as_tuple().exponent
    if not isinstance(exponent, int) or exponent < -3:
        raise ValueError
    if quantity.is_zero():
        return 0
    numerator, denominator = quantity.as_integer_ratio()
    return numerator * 1000 // denominator


def _quantity(units: int) -> Decimal:
    return Decimal(f"{units}e-3")


def _check_cents(value: int) -> None:
    if type(value) is not int or not 0 <= value < 2**63:
        raise ValueError


def rounded_ratio(value: int, part: int, total: int) -> int:
    """Round a nonnegative ratio once. Sales may exceed the stock on hand."""
    quotient, remainder = divmod(value * part, total)
    return quotient + int(2 * remainder >= total)


@dataclass(frozen=True)
class Stock:
    quantity: Decimal
    value_cents: int | None

    def __post_init__(self) -> None:
        units = quantity_thousandths(self.quantity)
        if self.value_cents is not None:
            _check_cents(self.value_cents)
        if units < 0 and self.value_cents is not None:
            raise ValueError
        if units == 0 and self.value_cents != 0:
            raise ValueError
        object.__setattr__(self, "quantity", _quantity(units))

    def cost_for(self, quantity: Decimal) -> int | None:
        """Allocate at the current ratio. Nonpositive stock has no current ratio."""
        part = quantity_thousandths(quantity)
        if part <= 0:
            raise ValueError
        total = quantity_thousandths(self.quantity)
        if self.value_cents is None or total <= 0:
            return None
        cost = rounded_ratio(self.value_cents, part, total)
        _check_cents(cost)
        return cost


@dataclass(frozen=True)
class Receipt:
    before: Stock
    after: Stock
    shortfall: Decimal
    reconcile_cents: int

    def reverse(self, current: Stock) -> Stock:
        """Restore a matching snapshot. Check movement ID separately at posting."""
        if current != self.after:
            raise ValueError
        return self.before


def receive(before: Stock, quantity: Decimal, cost_cents: int) -> Receipt:
    added = quantity_thousandths(quantity)
    if added <= 0:
        raise ValueError
    _check_cents(cost_cents)
    opening = quantity_thousandths(before.quantity)
    closing = opening + added
    covered = min(added, max(0, -opening))
    if covered:
        # Value only the units left on hand. Keep the residual for reconciliation.
        retained = rounded_ratio(cost_cents, added - covered, added)
        value = retained if closing >= 0 else None
        reconcile = cost_cents - retained
    else:
        value = None if before.value_cents is None else before.value_cents + cost_cents
        reconcile = 0
    return Receipt(
        before, Stock(_quantity(closing), value), _quantity(covered), reconcile
    )


def adjust(before: Stock, reason: str, quantity: Decimal) -> Stock:
    """A count replaces the quantity. Losses remove the stated quantity."""
    opening = quantity_thousandths(before.quantity)
    amount = quantity_thousandths(quantity)
    if reason == "count" and amount >= 0:
        closing = amount
    elif reason in ("damage", "theft", "expiry") and amount > 0:
        closing = opening - amount
    else:
        raise ValueError
    if closing == opening:
        return before
    if closing == 0:
        return Stock(Decimal(0), 0)
    if closing < 0 or closing > opening or before.value_cents is None:
        return Stock(_quantity(closing), None)
    removed = rounded_ratio(before.value_cents, opening - closing, opening)
    return Stock(_quantity(closing), before.value_cents - removed)
