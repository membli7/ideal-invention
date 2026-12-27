"""Flat string-only JSON with explicit fields and a per-route byte limit."""

import json
from collections.abc import Set as AbstractSet
from uuid import UUID

from django.http import HttpRequest, HttpResponse
from django.views.decorators.debug import sensitive_variables


def _unique_strings(pairs: list[tuple[str, object]]) -> dict[str, str]:
    data: dict[str, str] = {}
    for key, value in pairs:
        if key in data or not isinstance(value, str):
            raise ValueError
        data[key] = value
    return data


@sensitive_variables()
def parse_fields(
    request: HttpRequest, fields: AbstractSet[str], *, max_bytes: int
) -> dict[str, str] | HttpResponse:
    if request.GET:
        return HttpResponse(status=400)
    if request.content_type != "application/json":
        return HttpResponse(status=415)
    body = request.read(max_bytes + 1)
    if len(body) > max_bytes:
        return HttpResponse(status=413)
    try:
        data = json.loads(body.decode("utf-8"), object_pairs_hook=_unique_strings)
        if not isinstance(data, dict) or data.keys() != fields:
            raise ValueError
        for name in fields & {"request_id", "attempt_id"}:
            key = UUID(data[name])
            if key.version != 4 or str(key) != data[name]:
                raise ValueError
        return data
    except (ValueError, RecursionError):
        return HttpResponse(status=400)
