"""Revalidate reviewed CSV and commit the whole batch or none of it."""

import json
from uuid import UUID

from django.views.decorators.debug import sensitive_variables

from accounts.models import User
from shops.permissions import Action
from shops.scope import shop_scope

from .creation import _insert
from .inputs import parse_product
from .product_csv import MAX_ROWS, preview_rows


def _envelope(pairs: list[tuple[str, object]]) -> dict[str, object]:
    if len(pairs) != 2 or {key for key, _ in pairs} != {"csv", "request_ids"}:
        raise ValueError
    return dict(pairs)


@sensitive_variables()
def confirm_import(user: User, shop_id: UUID, body: bytes) -> list[UUID]:
    with shop_scope(user, shop_id, Action.MANAGE_PRODUCTS) as actor:
        try:
            data = json.loads(body.decode("utf-8"), object_pairs_hook=_envelope)
        except RecursionError:
            raise ValueError from None
        if (
            not isinstance(data, dict)
            or not isinstance(data["csv"], str)
            or not data["csv"]
        ):
            raise ValueError
        keys = data["request_ids"]
        if (
            not isinstance(keys, list)
            or not 1 <= len(keys) <= MAX_ROWS
            or not all(isinstance(k, str) for k in keys)
            or len(set(keys)) != len(keys)
        ):
            raise ValueError
        rows = preview_rows(data["csv"].encode("utf-8"))
        if len(keys) != len(rows) or any(r.error for r in rows):
            raise ValueError
        payloads = [
            {**r.fields, "request_id": k} for r, k in zip(rows, keys, strict=True)
        ]
        values = [parse_product(payload) for payload in payloads]
        # Serialize batches from one owner. The outer shop transaction rolls
        # back every earlier insert and trigger on a later conflict.
        if (
            not User.objects.select_for_update()
            .filter(pk=user.pk, is_active=True)
            .exists()
        ):
            raise PermissionError
        for value, payload in sorted(
            zip(values, payloads, strict=True), key=lambda pair: pair[0].id
        ):
            _insert(shop_id, actor.pk, payload, value)
        return [v.id for v in values]
