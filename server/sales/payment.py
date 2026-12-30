"""Validate a sale's tender against the server's priced basket, without posting."""

from dataclasses import dataclass
from uuid import UUID

from shops.models import Membership
from shops.permissions import Action, allows

from .pricing import AmountSale, PricedItem


@dataclass(frozen=True, slots=True)
class Settlement:
    cash_cents: int
    mpesa_cents: int
    credit_cents: int
    customer_id: UUID | None
    known_cost_cents: int
    has_unknown_cost: bool
    unknown_revenue_cents: int
    unitemised_cents: int

    @property
    def received_cents(self) -> int:
        return self.cash_cents + self.mpesa_cents

    @property
    def revenue_cents(self) -> int:
        return self.received_cents + self.credit_cents

    @property
    def cost_cents(self) -> int | None:
        return None if self.has_unknown_cost else self.known_cost_cents


def settle(
    lines: tuple[PricedItem | AmountSale, ...],
    role: str,
    *,
    cash: int = 0,
    mpesa: int = 0,
    credit: int = 0,
    customer_id: UUID | None = None,
) -> Settlement:
    """The posting service must resolve the role and customer in the locked shop."""
    if not allows(role, Action.RECORD_SALE):
        raise PermissionError
    for cents in (cash, mpesa, credit):
        if type(cents) is not int or not 0 <= cents < 2**63:
            raise ValueError
    if credit:
        if role != Membership.Role.OWNER:
            raise PermissionError
        if not isinstance(customer_id, UUID) or customer_id.version != 4:
            raise ValueError
    elif customer_id is not None:
        raise ValueError

    revenue = known = unknown = unitemised = 0
    incomplete = False
    for line in lines:
        if isinstance(line, AmountSale):
            if len(lines) != 1:
                raise ValueError
            unitemised = line.revenue_cents
        elif line.discount_cents and role != Membership.Role.OWNER:
            raise PermissionError
        revenue += line.revenue_cents
        if line.cost_cents is None:
            # Even a fully discounted line can have unresolved COGS.
            incomplete = True
            unknown += line.revenue_cents
        else:
            known += line.cost_cents
    if not 0 < revenue < 2**63 or known >= 2**63 or revenue != cash + mpesa + credit:
        raise ValueError
    return Settlement(
        cash, mpesa, credit, customer_id, known, incomplete, unknown, unitemised
    )
