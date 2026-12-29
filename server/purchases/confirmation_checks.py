"""Post assigned stock without access to priced rows, including concurrent retries."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from itertools import count
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections

from accounts.models import User
from audit.models import AuditEvent
from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.changes import change_staff
from shops.creation import RequestConflict, create_shop
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .assignments import assign_delivery
from .confirmations import confirm_delivery
from .models import (
    DeliveryConfirmation,
    Purchase,
    PurchaseLine,
    StockMovement,
    StockReceipt,
)
from .orders import place_order
from .receiving import receive_order
from .reversals import reverse_receipt

numbers = count()


class ConfirmationTests(TestCase):
    def setUp(self) -> None:
        self.owner, self.staff, self.other = [
            User.objects.create_user("073" + str(next(numbers)).zfill(7))
            for _ in range(3)
        ]
        self.shop = create_shop(self.owner, uuid4(), "Store")
        self.member = change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        change_staff(self.owner, self.shop, uuid4(), self.other.pk, True)
        self.p, self.q = [
            create_product(self.owner, self.shop, details()) for _ in range(2)
        ]
        self.items = {str(self.p): "1250", str(self.q): "1000"}
        self.lines = [
            {
                "product_id": pk,
                "unit": "kg",
                "quantity_thousandths": qty,
                "cost_cents": cost,
            }
            for (pk, qty), cost in zip(self.items.items(), ("1999", "0"), strict=True)
        ]
        self.order = place_order(self.owner, self.shop, uuid4(), None, self.lines)
        self.assignment = assign_delivery(
            self.owner, self.shop, uuid4(), self.order, self.member
        )
        self.key = uuid4()

    def test_exact_post_retry_cost_isolation_and_reversal(self) -> None:
        prior = place_order(self.owner, self.shop, uuid4(), None, [self.lines[0]])
        receive_order(self.owner, self.shop, uuid4(), prior)
        for data in (self.items, dict(reversed(self.items.items()))):
            self.assertEqual(
                confirm_delivery(
                    self.staff, self.shop, self.key, self.assignment, data
                ),
                self.key,
            )
        with self.assertRaises(RequestConflict):
            confirm_delivery(
                self.staff, self.shop, uuid4(), self.assignment, self.items
            )
        with self.assertRaises(RequestConflict):
            confirm_delivery(
                self.staff,
                self.shop,
                self.key,
                self.assignment,
                {**self.items, str(self.p): "10"},
            )
        with shop_scope(self.staff, self.shop, Action.RECEIVE_STOCK):
            for table in (Purchase, PurchaseLine, StockMovement, StockReceipt):
                self.assertFalse(table.objects.filter(shop_id=self.shop).exists())
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            rows = StockMovement.objects.filter(shop_id=self.shop, receipt_id=self.key)
            self.assertEqual(rows.count(), 2)
            self.assertEqual(rows.get(product_id=self.q).after_cents, 0)
            row = rows.get(product_id=self.p)
            self.assertEqual(
                (row.sequence, row.after_quantity, row.after_cents),
                (2, Decimal("2.500"), 3998),
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=self.shop,
                    subject_id=self.key,
                    membership_id=self.member,
                    reason="RECEIVED",
                ).count(),
                1,
            )
        rev = reverse_receipt(self.owner, self.shop, uuid4(), self.key)
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            self.assertEqual(
                StockMovement.objects.get(
                    shop_id=self.shop, reversal_id=rev, product_id=self.p
                ).after_cents,
                1999,
            )

    def test_deny_wrong_actor_wrong_shop_or_reactivated_account(self) -> None:
        foreign = create_shop(self.owner, uuid4(), "Other")
        change_staff(self.owner, foreign, uuid4(), self.staff.pk, True)
        for user, shop in (
            (self.other, self.shop),
            (self.staff, foreign),
            (self.owner, self.shop),
        ):
            with self.assertRaises(PermissionError):
                confirm_delivery(user, shop, self.key, self.assignment, self.items)
        for active in (False, True):
            change_staff(self.owner, self.shop, uuid4(), self.staff.pk, active)
            with self.assertRaises(ShopNotVisible):
                confirm_delivery(
                    self.staff, self.shop, self.key, self.assignment, self.items
                )
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            self.assertFalse(StockMovement.objects.filter(shop_id=self.shop).exists())

    def test_malformed_mismatched_and_stale_are_atomic(self) -> None:
        for data in (
            {},
            {str(self.p): "0"},
            {str(self.p): "01"},
            {"cost_cents": "1"},
            {str(self.p): "1.5"},
        ):
            with self.assertRaises(ValueError):
                confirm_delivery(self.staff, self.shop, self.key, self.assignment, data)
        for data in (
            {str(self.p): "1250"},
            {**self.items, str(self.q): "999"},
            {**self.items, str(uuid4()): "10"},
        ):
            with self.assertRaises(RequestConflict):
                confirm_delivery(self.staff, self.shop, self.key, self.assignment, data)
        with (
            self.assertRaises(IntegrityError),
            shop_scope(self.staff, self.shop, Action.RECEIVE_STOCK),
        ):
            DeliveryConfirmation.objects.create(
                id=self.key,
                shop_id=self.shop,
                actor_id=self.member,
                assignment_id=self.assignment,
                quantities={str(self.p): "999"},
            )
        change_product(
            self.owner, self.shop, self.p, {**details(), "version": "1", "unit": "g"}
        )
        with self.assertRaises(RequestConflict):
            confirm_delivery(
                self.staff, self.shop, self.key, self.assignment, self.items
            )
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            self.assertFalse(StockReceipt.objects.filter(shop_id=self.shop).exists())
            self.assertFalse(StockMovement.objects.filter(shop_id=self.shop).exists())

    def test_concurrent_owner_and_attendant_one_delivery(self) -> None:
        barrier = Barrier(2, timeout=10)

        def post(owner: bool) -> UUID | None:
            try:
                barrier.wait()
                if owner:
                    return receive_order(self.owner, self.shop, uuid4(), self.order)
                return confirm_delivery(
                    self.staff, self.shop, self.key, self.assignment, self.items
                )
            except RequestConflict:
                return None
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(post, owner) for owner in (True, False)]
            self.assertEqual(sum(job.result(timeout=15) is not None for job in jobs), 1)
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            self.assertEqual(StockReceipt.objects.filter(shop_id=self.shop).count(), 1)
            self.assertEqual(StockMovement.objects.filter(shop_id=self.shop).count(), 2)

    def test_overflow_rolls_back_every_line_and_hides_private_values(self) -> None:
        prior = place_order(
            self.owner,
            self.shop,
            uuid4(),
            None,
            [{**self.lines[0], "quantity_thousandths": "9007199254740991"}],
        )
        receive_order(self.owner, self.shop, uuid4(), prior)
        with self.assertRaises(RequestConflict):
            confirm_delivery(
                self.staff, self.shop, self.key, self.assignment, self.items
            )
        with shop_scope(self.owner, self.shop, Action.VIEW_COST):
            self.assertFalse(
                StockReceipt.objects.filter(shop_id=self.shop, pk=self.key).exists()
            )
            self.assertEqual(StockMovement.objects.filter(shop_id=self.shop).count(), 1)

    def test_owner_already_received_and_direct_wrong_recipient_fail(self) -> None:
        with self.assertRaises(ValueError):
            confirm_delivery(
                self.staff, self.shop, UUID(int=0), self.assignment, self.items
            )
        with (
            self.assertRaises(ProgrammingError),
            shop_scope(self.other, self.shop, Action.RECEIVE_STOCK),
        ):
            DeliveryConfirmation.objects.create(
                id=self.key,
                shop_id=self.shop,
                actor_id=self.member,
                assignment_id=self.assignment,
                quantities=self.items,
            )
        receive_order(self.owner, self.shop, uuid4(), self.order)
        with self.assertRaises(RequestConflict):
            confirm_delivery(
                self.staff, self.shop, self.key, self.assignment, self.items
            )
        with shop_scope(self.staff, self.shop, Action.RECEIVE_STOCK):
            self.assertFalse(
                DeliveryConfirmation.objects.filter(shop_id=self.shop).exists()
            )
