from decimal import Decimal, localcontext
from uuid import UUID, uuid4

from django.test import SimpleTestCase

from catalog.inputs import parse_product


def details() -> dict[str, str]:
    return {
        "request_id": str(uuid4()),
        "name_en": "Tea",
        "name_sw": "Chai",
        "unit": "kg",
        "barcode": "",
        "sell_price_cents": "2550",
        "reorder_thousandths": "3250",
    }


class ProductInputTests(SimpleTestCase):
    def test_exact_bounds_and_uuid(self) -> None:
        data = details()
        for cents, qty, expected in (
            ("1", "0", "0.000"),
            ("12", "1", "0.001"),
            ("9007199254740991", "9007199254740991", "9007199254740.991"),
        ):
            value = parse_product(
                {
                    **data,
                    "barcode": "00012",
                    "sell_price_cents": cents,
                    "reorder_thousandths": qty,
                }
            )
            self.assertEqual(value.id, UUID(data["request_id"]))
            self.assertEqual(value.barcode, "00012")
            self.assertEqual(value.sell_price_cents, int(cents))
            self.assertEqual(value.reorder_level, Decimal(expected))

    def test_reject_coercion_invalid_precision_and_untrusted_fields(self) -> None:
        data = details()
        numbers: tuple[object, ...] = (
            None,
            True,
            1,
            "01",
            "2.50",
            "1e3",
            "-1",
            "٣",
            "1 ",
            "9007199254740992",
            "9" * 5000,
        )
        bad: dict[str, tuple[object, ...]] = {
            "request_id": (str(UUID(int=1)), uuid4().hex, None),
            "barcode": ("001 2", "0" * 129, "é", "\n"),
            "name_en": ("", " \t", "Tea\x00", " Tea", "\ud800", "a" * 121),
            "name_sw": ("", "Chai ", "a" * 121),
            "unit": ("", "g\n", "u" * 33),
            "sell_price_cents": (*numbers, "0"),
            "reorder_thousandths": numbers,
            "shop_id": (str(uuid4()),),
            "is_archived": (True,),
        }
        for field, values in bad.items():
            for value in values:
                with (
                    self.subTest(field=field, value=value),
                    self.assertRaises(ValueError),
                ):
                    parse_product({**data, field: value})
        for field in data:
            with self.subTest(missing=field), self.assertRaises(ValueError):
                parse_product({k: v for k, v in data.items() if k != field})

    def test_ambient_precision_cannot_round_a_reorder_level(self) -> None:
        with localcontext() as context:
            context.prec = 4
            product = parse_product({**details(), "reorder_thousandths": "123456789"})
            self.assertEqual(product.reorder_level, Decimal("123456.789"))
