"""The stock page sends a sequence as a canonical decimal string."""

from decimal import Decimal
from unittest import TestCase
from unittest.mock import patch
from uuid import uuid4

from accounts.models import User
from purchases.post_web import _adjust


class AdjustmentRequestTests(TestCase):
    def test_large_stock_sequence_round_trips_without_expanding_quantity_limits(
        self,
    ) -> None:
        user, shop, key, product = User(), uuid4(), uuid4(), uuid4()
        payload: dict[str, object] = {
            "product_id": str(product),
            "unit": "kg",
            "reason": "damage",
            "sequence": str(2**63 - 2),
            "quantity_thousandths": "1",
        }
        with patch("purchases.post_web.adjust_stock", return_value=key) as save:
            self.assertEqual(_adjust(user, shop, key, payload), key)
            save.assert_called_once_with(
                user, shop, key, product, "kg", 2**63 - 2, "damage", Decimal("0.001")
            )
            save.reset_mock()
            for sequence in (
                "01",
                "-1",
                "+1",
                "1.5",
                "١",
                1,
                None,
                str(2**63 - 1),
                "1" * 20,
            ):
                with self.subTest(sequence=sequence), self.assertRaises(ValueError):
                    _adjust(user, shop, key, {**payload, "sequence": sequence})
            with self.assertRaises(ValueError):
                _adjust(user, shop, key, {**payload, "quantity_thousandths": "1" * 17})
            save.assert_not_called()
