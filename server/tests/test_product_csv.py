import csv
from io import StringIO

from django.test import SimpleTestCase

from catalog.product_csv import CsvLimit, preview_rows, spreadsheet_csv

HEADER = "name_en,name_sw,unit,barcode,sell_price_kes,reorder_level\r\n"
MILK = "Milk,Maziwa,L,00123,45.90,0.125\r\n"


class ProductCsvTests(SimpleTestCase):
    def test_preview_canonical_fields_and_exact_bounds(self) -> None:
        body = HEADER + '"Tea, ""green""",Chai,kg,,0.01,0\n' + MILK
        body += "Sugar,Sukari,kg,000,90071992547409.91,9007199254740.991"
        rows = preview_rows(body.encode("utf-8-sig"))
        self.assertEqual([r.line for r in rows], [2, 3, 4])
        self.assertTrue(all(r.error is None for r in rows))
        self.assertEqual(
            rows[0].fields,
            {
                "name_en": 'Tea, "green"',
                "name_sw": "Chai",
                "unit": "kg",
                "barcode": "",
                "sell_price_cents": "1",
                "reorder_thousandths": "0",
            },
        )
        self.assertEqual(
            rows[1].fields,
            {
                "name_en": "Milk",
                "name_sw": "Maziwa",
                "unit": "L",
                "barcode": "00123",
                "sell_price_cents": "4590",
                "reorder_thousandths": "125",
            },
        )
        for key in ("sell_price_cents", "reorder_thousandths"):
            self.assertEqual(rows[2].fields[key], "9007199254740991")

    def test_row_numbers_include_quoted_newlines_and_mark_both_duplicate_codes(
        self,
    ) -> None:
        body = HEADER + MILK + '"bad\nlabel",Chai,L,,2,0\n' + MILK + "a,b\n"
        body += "Tea,Chai,kg,x,2.005,0\nOil,Mafuta,L,,2,0.1234\n"
        body += "Tea,Chai,kg,,2,0\nTea,Chai,kg,,2,0"
        rows = preview_rows(body.encode())
        self.assertEqual(
            [(r.line, r.error) for r in rows],
            [
                (2, "duplicate_barcode"),
                (3, "invalid_product"),
                (5, "duplicate_barcode"),
                (6, "columns"),
                (7, "sell_price_kes"),
                (8, "reorder_level"),
                (9, None),
                (10, None),
            ],
        )
        self.assertTrue(all(not r.fields for r in rows if r.error))

    def test_bad_numbers_or_labels_never_become_valid(self) -> None:
        for field, values in {
            "45.90": ("0", "01", "-1", "1e2", "1.", " 1", "90071992547409.92", "９"),
            "0.125": ("1.1001", "1e3", "-0.1", "9007199254740.992"),
            "00123": ("x y", "b" * 129),
            "Maziwa": ("", "a" * 121, "a\u202eb"),
        }.items():
            for value in values:
                with self.subTest(value=value):
                    row = preview_rows((HEADER + MILK.replace(field, value)).encode())[
                        0
                    ]
                    self.assertTrue(row.error)
                    self.assertFalse(row.fields)

    def test_reject_bad_files_and_enforce_both_limits(self) -> None:
        for blob in (
            b"",
            HEADER.encode(),
            b"\xff",
            (HEADER + '"unterminated').encode(),
            (HEADER.replace("barcode", "unit") + MILK).encode(),
            b"%PDF-1.5\n",
            (HEADER + MILK + "\x00").encode(),
        ):
            with self.subTest(size=len(blob)), self.assertRaises(ValueError):
                preview_rows(blob)
        self.assertEqual(len(preview_rows((HEADER + MILK * 200).encode())), 200)
        for blob in (b"a" * 131073, (HEADER + MILK * 201).encode()):
            with self.assertRaises(CsvLimit):
                preview_rows(blob)

    def test_quote_fields_and_mark_untrusted_formula_starts_as_text(self) -> None:
        risky = [
            "=1+1",
            "+1",
            "-2",
            "@x",
            "\t=2",
            "\r=2",
            "\n+3",
            " \ufeff=4",
            "＝5",
            "＋6",
            "－7",
            "＠8",
            "\u200b@x",
        ]
        safe = ['Tea, "local"', "a;=7", "00123", "Maziwa", ""]
        result = spreadsheet_csv([safe, risky])
        rows = list(
            csv.reader(StringIO(result.decode("utf-8"), newline=""), strict=True)
        )
        self.assertEqual(rows[0], safe)
        self.assertEqual(rows[1], ["text: " + v for v in risky])
        self.assertIn(b'"Tea, ""local"""', result)
        self.assertIn(b'"a;=7"', result)
