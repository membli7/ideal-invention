"""Calculate a sale line from server-side catalog and stock snapshots."""

from dataclasses import dataclass
from decimal import Decimal

from catalog.models import MAX_CENTS
from purchases.valuation import Stock


@dataclass(frozen=True, slots=True)
class AmountSale:
    revenue_cents: int
    cost_cents: None = None


@dataclass(frozen=True, slots=True)
class PricedItem:
    discount_cents: int
    revenue_cents: int
    cost_cents: int | None
    after: Stock

    @property
    def negative_stock(self) -> bool:
        return self.after.quantity < 0


def amount_sale(cents: int) -> AmountSale:
    if type(cents) is not int or not 0 < cents < 2**63:
        raise ValueError
    return AmountSale(cents)


def _thousandths(quantity: Decimal) -> int:
    # Stock and cost_for validate precision before this conversion.
    numerator, denominator = quantity.as_integer_ratio()
    return numerator * 1000 // denominator


def price_item(
    before: Stock,
    unit_price_cents: int,
    quantity: Decimal,
    *,
    discount_cents: int = 0,
    last_known: Stock | None = None,
) -> PricedItem:
    """Apply an approved fixed line discount. Callers authorize and lock first."""
    if type(unit_price_cents) is not int or not 1 <= unit_price_cents <= MAX_CENTS:
        raise ValueError
    basis = before
    if before.quantity <= 0 and last_known is not None:
        if last_known.quantity <= 0 or last_known.value_cents is None:
            raise ValueError
        basis = last_known
    cost = basis.cost_for(quantity)
    sold = _thousandths(quantity)
    gross = (sold * unit_price_cents + 500) // 1000
    if type(discount_cents) is not int or not 0 <= discount_cents <= gross < 2**63:
        raise ValueError

    remaining = _thousandths(before.quantity) - sold
    value = None
    if remaining == 0:
        value = 0
    elif remaining > 0 and before.value_cents is not None and cost is not None:
        value = before.value_cents - cost
    after = Stock(Decimal(f"{remaining}e-3"), value)
    return PricedItem(discount_cents, gross - discount_cents, cost, after)
