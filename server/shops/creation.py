"""Create a new shop once per authenticated account and request."""

from uuid import UUID, uuid4

from accounts.models import User

from .models import Membership, ShopCreation
from .scope import _identity


class RequestConflict(Exception):
    pass


def create_shop(user: User, request_id: UUID, name: str) -> UUID:
    if (
        request_id.version != 4
        or not 1 <= len(name) <= 120
        or name != name.strip()
        or not name.isprintable()
    ):
        raise ValueError
    with _identity(user):
        # Serialize retries even when this account has no memberships yet.
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
        ):
            raise PermissionError
        memberships = Membership.objects.filter(user=user, is_active=True)
        owners = memberships.filter(role=Membership.Role.OWNER)
        if memberships.exists() and not owners.exists():
            raise PermissionError
        previous = ShopCreation.objects.filter(user=user, request_id=request_id).first()
        if previous is not None:
            if not owners.filter(shop_id=previous.shop_id).exists():
                raise PermissionError
            if previous.name != name:
                raise RequestConflict
            return previous.shop_id
        # The database creates all three dependent records in this statement.
        return ShopCreation.objects.create(
            user=user, request_id=request_id, shop_id=uuid4(), name=name
        ).shop_id
