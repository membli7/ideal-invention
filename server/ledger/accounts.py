"""Resolve the same account for every posting of a given kind in a shop."""

from uuid import UUID

from accounts.models import User
from shops.models import Membership
from shops.permissions import Action
from shops.scope import shop_scope

from .models import Account, Kind


def account_for(actor: Membership, kind: object) -> UUID:
    """For use inside the posting transaction, under forced row security."""
    if not isinstance(kind, Kind):
        raise TypeError
    if not actor.is_active or actor.role != Membership.Role.OWNER:
        raise PermissionError
    account, _ = Account.objects.get_or_create(
        shop_id=actor.shop_id, kind=kind, defaults={"actor": actor}
    )
    return account.id


def ensure_account(user: User, shop_id: UUID, kind: object) -> UUID:
    with shop_scope(user, shop_id, Action.MANAGE_LEDGER) as actor:
        return account_for(actor, kind)
