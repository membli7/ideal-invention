"""Bounded CSV preview without storage or business writes."""

import csv
import re
import unicodedata
from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass
from io import StringIO

from .inputs import product_labels
from .models import MAX_CENTS

MAX_BYTES = 128 * 1024
MAX_ROWS = 200
_HEADER = ["name_en", "name_sw", "unit", "barcode", "sell_price_kes", "reorder_level"]


class CsvLimit(ValueError):
    pass


@dataclass(frozen=True)
class PreviewRow:
    line: int
    fields: dict[str, str]
    error: str | None = None


def _scaled(text: str, places: int, minimum: int) -> str | None:
    if not re.fullmatch(r"(?:0|[1-9][0-9]{0,13})(?:\.[0-9]{1,3})?", text):
        return None
    whole, _, fraction = text.partition(".")
    if len(fraction) > places:
        return None
    number = int(whole + fraction.ljust(places, "0"))
    return str(number) if minimum <= number <= MAX_CENTS else None


def _preview(line: int, cells: list[str]) -> PreviewRow:
    if len(cells) != len(_HEADER):
        return PreviewRow(line, {}, "columns")
    price = _scaled(cells[4], 2, 1)
    if price is None:
        return PreviewRow(line, {}, "sell_price_kes")
    level = _scaled(cells[5], 3, 0)
    if level is None:
        return PreviewRow(line, {}, "reorder_level")
    fields = dict(zip(_HEADER[:4], cells[:4], strict=True))
    fields.update(sell_price_cents=price, reorder_thousandths=level)
    try:
        product_labels(fields)
    except ValueError:
        return PreviewRow(line, {}, "invalid_product")
    return PreviewRow(line, fields)


def preview_rows(body: bytes) -> list[PreviewRow]:
    if len(body) > MAX_BYTES:
        raise CsvLimit
    if b"\x00" in body:
        raise ValueError
    rows: list[PreviewRow] = []
    try:
        source = StringIO(body.decode("utf-8-sig"), newline="")
        reader = csv.reader(source, strict=True)
        if next(reader, None) != _HEADER:
            raise ValueError
        while True:
            line = reader.line_num + 1
            cells = next(reader, None)
            if cells is None:
                break
            if len(rows) >= MAX_ROWS:
                raise CsvLimit
            rows.append(_preview(line, cells))
    except (csv.Error, UnicodeDecodeError):
        raise ValueError from None
    if not rows:
        raise ValueError
    counts = Counter(row.fields.get("barcode") for row in rows)
    return [
        PreviewRow(row.line, {}, "duplicate_barcode")
        if row.fields.get("barcode") and counts[row.fields["barcode"]] > 1
        else row
        for row in rows
    ]


def _spreadsheet_cell(value: str) -> str:
    # A visible marker survives tools that remove an initial apostrophe.
    for char in value:
        if char in "=+-@＝＋－＠\t\r\n":
            return "text: " + value
        if not (char.isspace() or unicodedata.category(char) in {"Cf", "Cc"}):
            break
    return value


def spreadsheet_csv(rows: Iterable[Iterable[str]]) -> bytes:
    output = StringIO(newline="")
    writer = csv.writer(output, quoting=csv.QUOTE_ALL)
    for row in rows:
        writer.writerow(_spreadsheet_cell(cell) for cell in row)
    return output.getvalue().encode("utf-8")
