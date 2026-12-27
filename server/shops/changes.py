"""Grant or withdraw attendant access without changing an owner's role."""

from uuid import UUID, uuid4

from accounts.models import User

from .creation import RequestConflict
from .models import Membership, StaffChange
from .permissions import Action
from .scope import ShopNotVisible, shop_scope


def change_staff(
    user: User, shop_id: UUID, request_id: UUID, account_id: UUID, active: bool
) -> UUID:
    if request_id.version != 4 or not isinstance(active, bool):
        raise ValueError
    with shop_scope(user, shop_id, Action.MANAGE_STAFF) as actor:
        if account_id == user.pk:
            raise PermissionError
        # Lock in UUID order across shops, including the first assignment.
        accounts = {
            u.pk: u.is_active
            for u in User.objects.select_for_update()
            .filter(pk__in=(user.pk, account_id))
            .only("id", "is_active")
            .order_by("pk")
        }
        if not accounts.get(user.pk):
            raise PermissionError
        previous = StaffChange.objects.filter(
            shop_id=shop_id, actor=actor, request_id=request_id
        ).first()
        if previous is not None:
            if previous.user_id != account_id or previous.active != active:
                raise RequestConflict
            return previous.target_id
        current = Membership.objects.filter(shop_id=shop_id, user_id=account_id).first()
        if current is not None and current.role != Membership.Role.ATTENDANT:
            raise PermissionError
        if (active and not accounts.get(account_id)) or (
            not active and current is None
        ):
            raise ShopNotVisible
        if current is not None and current.is_active == active:
            raise RequestConflict
        return StaffChange.objects.create(
            shop_id=shop_id,
            actor=actor,
            request_id=request_id,
            user_id=account_id,
            target_id=uuid4() if current is None else current.pk,
            active=active,
        ).target_id
