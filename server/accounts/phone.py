"""Normalize the accepted Kenyan mobile display forms without logging input."""

import re


class InvalidPhone(ValueError):
    pass


def normalize_phone(value: object) -> str:
    if not isinstance(value, str) or len(value) > 24:
        raise InvalidPhone
    if not re.fullmatch(r"\+?[0-9]+(?:[ -][0-9]+)*", value):
        raise InvalidPhone
    compact = value.replace(" ", "").replace("-", "")
    match = re.fullmatch(r"(?:0|\+?254)([17][0-9]{8})", compact)
    if match is None:
        raise InvalidPhone
    return "+254" + match[1]
