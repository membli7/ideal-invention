"""Shop-scoped delivery selection under the restricted login."""

from decimal import Decimal
from itertools import count
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import ProgrammingError, transaction

from accounts.models import User
from audit.models import AuditEvent
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.changes import change_staff
from shops.creation import RequestConflict, create_shop
from shops.permissions import Action
from shops.scope import ShopNotVisible, shop_scope

from .assignments import assign_delivery, delivery_items
from .models import DeliveryAssignment, DeliveryItem, Purchase, PurchaseLine
from .orders import place_order
from .receiving import receive_order

numbers = count()


class AssignmentTests(TestCase):
    def setUp(self) -> None:
        self.owner, self.staff, self.other = [
            User.objects.create_user("0726" + str(next(numbers)).zfill(6))
            for _ in range(3)
        ]
        self.shop = create_shop(self.owner, uuid4(), "Store")
        self.target = change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        self.second = change_staff(self.owner, self.shop, uuid4(), self.other.pk, True)
        self.product = create_product(self.owner, self.shop, details())
        self.order = place_order(
            self.owner,
            self.shop,
            uuid4(),
            None,
            [
                {
                    "product_id": str(self.product),
                    "unit": "kg",
                    "quantity_thousandths": "1250",
                    "cost_cents": "5907",
                }
            ],
        )
        self.key = uuid4()

    def test_assigned_attendant_sees_only_expected_quantities(self) -> None:
        for _ in range(2):
            self.assertEqual(
                assign_delivery(
                    self.owner, self.shop, self.key, self.order, self.target
                ),
                self.key,
            )
        self.assertEqual(
            delivery_items(self.staff, self.shop, self.key),
            [
                {
                    "product_id": str(self.product),
                    "unit": "kg",
                    "quantity_thousandths": "1250",
                }
            ],
        )
        with shop_scope(self.staff, self.shop, Action.RECEIVE_STOCK):
            self.assertFalse(Purchase.objects.filter(pk=self.order).exists())
            self.assertFalse(
                PurchaseLine.objects.filter(purchase_id=self.order).exists()
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DeliveryItem.objects.filter(assignment_id=self.key).delete()
        with shop_scope(self.owner, self.shop, Action.VIEW_AUDIT):
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=self.shop, subject_id=self.key, reason="ASSIGNED"
                ).count(),
                1,
            )
        with self.assertRaises(RequestConflict):
            assign_delivery(self.owner, self.shop, self.key, self.order, self.second)
        with self.assertRaises(RequestConflict):
            assign_delivery(self.owner, self.shop, uuid4(), self.order, self.second)

    def test_other_members_revocation_and_cross_shop(self) -> None:
        foreign = create_shop(self.owner, uuid4(), "Other")
        member = change_staff(self.owner, foreign, uuid4(), self.staff.pk, True)
        for shop, target in ((foreign, member), (self.shop, member)):
            with self.assertRaises(ShopNotVisible):
                assign_delivery(self.owner, shop, self.key, self.order, target)
        with self.assertRaises(PermissionError):
            assign_delivery(self.staff, self.shop, self.key, self.order, self.target)
        assign_delivery(self.owner, self.shop, self.key, self.order, self.target)
        for user, shop in ((self.other, self.shop), (self.staff, foreign)):
            with self.assertRaises(ShopNotVisible):
                delivery_items(user, shop, self.key)
            with shop_scope(user, shop, Action.RECEIVE_STOCK):
                self.assertFalse(
                    DeliveryAssignment.objects.filter(pk=self.key).exists()
                )
                self.assertFalse(
                    DeliveryItem.objects.filter(assignment_id=self.key).exists()
                )
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        with self.assertRaises(ShopNotVisible):
            delivery_items(self.staff, self.shop, self.key)

        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, True)
        with self.assertRaises(ShopNotVisible):
            delivery_items(self.staff, self.shop, self.key)

    def test_no_assignment_after_receipt_or_for_inactive_member(self) -> None:
        change_staff(self.owner, self.shop, uuid4(), self.staff.pk, False)
        with self.assertRaises(ShopNotVisible):
            assign_delivery(self.owner, self.shop, self.key, self.order, self.target)
        receive_order(self.owner, self.shop, uuid4(), self.order)
        with self.assertRaises(RequestConflict):
            assign_delivery(self.owner, self.shop, self.key, self.order, self.second)

    def test_assignment_key_is_bound_to_order_and_only_trigger_writes_items(
        self,
    ) -> None:
        with self.assertRaises(ValueError):
            assign_delivery(self.owner, self.shop, UUID(int=1), self.order, self.target)
        assign_delivery(self.owner, self.shop, self.key, self.order, self.target)
        other = place_order(
            self.owner,
            self.shop,
            uuid4(),
            None,
            [
                {
                    "product_id": str(self.product),
                    "unit": "kg",
                    "quantity_thousandths": "2",
                    "cost_cents": "500",
                }
            ],
        )
        with self.assertRaises(RequestConflict):
            assign_delivery(self.owner, self.shop, self.key, other, self.target)
        with shop_scope(self.owner, self.shop, Action.MANAGE_STAFF):
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DeliveryItem.objects.create(
                    id=uuid4(),
                    shop_id=self.shop,
                    assignment_id=self.key,
                    product_id=self.product,
                    unit="kg",
                    quantity=Decimal(1),
                )
            self.assertFalse(
                DeliveryAssignment.objects.filter(purchase_id=other).exists()
            )
        with (
            shop_scope(self.staff, self.shop, Action.RECEIVE_STOCK) as actor,
            self.assertRaises(ProgrammingError),
            transaction.atomic(),
        ):
            DeliveryAssignment.objects.create(
                id=uuid4(),
                shop_id=self.shop,
                actor=actor,
                recipient=actor,
                purchase_id=other,
                access_version=1,
            )
