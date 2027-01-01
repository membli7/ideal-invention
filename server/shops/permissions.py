"""Only the server selects an action and resolves the stored role."""

from enum import Enum, auto

from .models import Membership


class Action(Enum):
    VIEW_SHOP = auto()
    RECORD_SALE = auto()
    RECEIVE_STOCK = auto()
    VIEW_COST = auto()
    VIEW_PROFIT = auto()
    EXPORT = auto()
    MANAGE_STAFF = auto()
    VIEW_AUDIT = auto()
    MANAGE_PRODUCTS = auto()
    MANAGE_SUPPLIERS = auto()
    MANAGE_PURCHASES = auto()
    ADJUST_STOCK = auto()
    MANAGE_LEDGER = auto()
    MANAGE_CREDIT = auto()


_SHARED = frozenset({Action.VIEW_SHOP, Action.RECORD_SALE, Action.RECEIVE_STOCK})
_OWNER = _SHARED.union(
    {
        Action.VIEW_COST,
        Action.VIEW_PROFIT,
        Action.EXPORT,
        Action.MANAGE_STAFF,
        Action.VIEW_AUDIT,
        Action.MANAGE_PRODUCTS,
        Action.MANAGE_SUPPLIERS,
        Action.MANAGE_PURCHASES,
        Action.ADJUST_STOCK,
        Action.MANAGE_LEDGER,
        Action.MANAGE_CREDIT,
    }
)


def allows(role: str, action: object) -> bool:
    if not isinstance(action, Action):
        return False
    if role == Membership.Role.OWNER:
        return action in _OWNER
    return role == Membership.Role.ATTENDANT and action in _SHARED
