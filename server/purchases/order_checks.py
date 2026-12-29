"""Restricted-role tests for the owner's priced order, before goods arrive."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction

from audit.models import AuditEvent
from catalog.runtime_checks import item
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .models import Purchase, PurchaseLine
from .orders import place_order
from .suppliers import create_supplier


class OrderTests(TestCase):
    def setUp(self) -> None:
        self.key = uuid4()
        self.supplier = create_supplier(OWNER, FIRST, uuid4(), "Depot")
        self.product = item()
        self.other = item()
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            self.product.save(force_insert=True)
            self.other.save(force_insert=True)
        self.line = {
            "product_id": str(self.product.pk),
            "unit": "L",
            "quantity_thousandths": "1250",
            "cost_cents": "101",
        }
        self.extra = {**self.line, "product_id": str(self.other.pk), "cost_cents": "0"}

    def test_replay_matches_every_value_and_audits_once(self) -> None:
        lines = [self.line, self.extra]
        for batch in (lines, lines[::-1]):
            self.assertEqual(
                place_order(OWNER, FIRST, self.key, self.supplier, batch), self.key
            )
        for conflict in ([self.line], [{**self.line, "cost_cents": "102"}, self.extra]):
            with self.assertRaises(RequestConflict):
                place_order(OWNER, FIRST, self.key, self.supplier, conflict)
        with self.assertRaises(RequestConflict):
            place_order(OWNER, FIRST, self.key, None, lines)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            order = Purchase.objects.get(shop_id=FIRST, pk=self.key)
            self.assertEqual(
                (order.total_cents, order.line_count, order.supplier_id),
                (101, 2, self.supplier),
            )
            rows = PurchaseLine.objects.filter(shop_id=FIRST, purchase=order)
            line = rows.get(product=self.product)
            self.assertEqual(
                (line.quantity, line.unit, line.cost_cents),
                (Decimal("1.250"), "L", 101),
            )
            self.assertEqual(rows.get(product=self.other).cost_cents, 0)
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST,
                    subject_id=self.key,
                    action="MANAGE_PURCHASES",
                    reason="CREATED",
                ).count(),
                1,
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                rows.update(cost_cents=1)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Purchase.objects.filter(pk=self.key).update(total_cents=1)

    def test_validate_all_lines_and_links_before_accepting(self) -> None:
        foreign = item(THIRD)
        with shop_scope(OWNER, THIRD, Action.MANAGE_PRODUCTS):
            foreign.save(force_insert=True)
        foreign_id = create_supplier(OWNER, THIRD, uuid4(), "Elsewhere")
        with self.assertRaises(ShopNotVisible):
            place_order(OWNER, FIRST, self.key, foreign_id, [self.line])
        with self.assertRaises(ShopNotVisible):
            place_order(
                OWNER,
                FIRST,
                self.key,
                None,
                [self.line, {**self.extra, "product_id": str(foreign.pk)}],
            )
        with self.assertRaises(RequestConflict):
            place_order(OWNER, FIRST, self.key, None, [{**self.line, "unit": "kg"}])
        for batch in ([], [self.line, self.line], [self.line] * 101):
            with self.assertRaises(ValueError):
                place_order(OWNER, FIRST, self.key, None, batch)
        for field, value in (
            ("unit", ""),
            ("product_id", "bad"),
            ("quantity_thousandths", "1.2"),
            ("quantity_thousandths", "0"),
            ("quantity_thousandths", "9007199254740992"),
            ("cost_cents", "-1"),
            ("cost_cents", "9007199254740992"),
            ("cost_cents", "01"),
            ("extra", "value"),
        ):
            with self.assertRaises(ValueError):
                place_order(
                    OWNER,
                    FIRST,
                    self.key,
                    None,
                    [self.line, {**self.extra, field: value}],
                )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(Purchase.objects.filter(pk=self.key).exists())
            self.assertFalse(AuditEvent.objects.filter(subject_id=self.key).exists())

    def test_costs_hidden_and_direct_inserts_scoped(self) -> None:
        place_order(OWNER, FIRST, self.key, None, [self.line])
        with self.assertRaises(ShopNotVisible):
            place_order(OTHER, FIRST, self.key, None, [self.line])
        with self.assertRaises(PermissionError):
            place_order(STAFF, FIRST, self.key, None, [self.line])
        for actor, shop in ((STAFF, FIRST), (OWNER, THIRD)):
            with shop_scope(actor, shop, Action.RECEIVE_STOCK) as member:
                self.assertFalse(Purchase.objects.filter(pk=self.key).exists())
                self.assertFalse(
                    PurchaseLine.objects.filter(purchase_id=self.key).exists()
                )
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    Purchase.objects.create(
                        id=uuid4(),
                        shop_id=FIRST,
                        actor=member,
                        line_count=1,
                        total_cents=2,
                    )
        with (
            shop_scope(OWNER, FIRST, Action.VIEW_COST),
            self.assertRaises(ProgrammingError),
            transaction.atomic(),
        ):
            PurchaseLine.objects.create(
                shop_id=FIRST,
                purchase_id=self.key,
                product=self.other,
                position=2,
                quantity=Decimal(1),
                unit="L",
                cost_cents=0,
            )

    def test_unfinished_or_mispriced_header_cannot_commit(self) -> None:
        for incomplete in (True, False):
            with (
                self.assertRaises(IntegrityError),
                shop_scope(OWNER, FIRST, Action.MANAGE_PURCHASES) as member,
            ):
                order = Purchase.objects.create(
                    id=self.key,
                    shop_id=FIRST,
                    actor=member,
                    line_count=1,
                    total_cents=2,
                )
                if not incomplete:
                    PurchaseLine.objects.create(
                        shop_id=FIRST,
                        purchase=order,
                        product=self.other,
                        position=1,
                        quantity=Decimal(1),
                        unit="L",
                        cost_cents=3,
                    )
            with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
                self.assertFalse(
                    AuditEvent.objects.filter(subject_id=self.key).exists()
                )

    def test_concurrent_duplicate(self) -> None:
        barrier = Barrier(2, timeout=10)

        def save() -> UUID:
            try:
                barrier.wait()
                return place_order(OWNER, FIRST, self.key, None, [self.line])
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(save) for _ in range(2)]
            self.assertEqual(
                [job.result(timeout=15) for job in jobs], [self.key, self.key]
            )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertEqual(
                PurchaseLine.objects.filter(purchase_id=self.key).count(), 1
            )

    def test_database_denies_unscoped_supplier_product_or_wrong_unit(self) -> None:
        supplier = create_supplier(OWNER, THIRD, uuid4(), "Other shop")
        foreign = item(THIRD)
        archived = item()
        archived.is_archived = True
        with shop_scope(OWNER, THIRD, Action.MANAGE_PRODUCTS):
            foreign.save(force_insert=True)
        with shop_scope(OWNER, FIRST, Action.MANAGE_PRODUCTS):
            archived.save(force_insert=True)
        with self.assertRaises(ShopNotVisible):
            place_order(
                OWNER,
                FIRST,
                self.key,
                None,
                [{**self.line, "product_id": str(archived.pk)}],
            )
        with shop_scope(OWNER, FIRST, Action.MANAGE_PURCHASES) as actor:
            with self.assertRaises(ProgrammingError), transaction.atomic():
                Purchase.objects.create(
                    id=self.key,
                    shop_id=FIRST,
                    actor=actor,
                    supplier_id=supplier,
                    line_count=1,
                    total_cents=1,
                )
            for product, unit in (
                (foreign, "L"),
                (archived, "L"),
                (self.product, "kg"),
            ):
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    order = Purchase.objects.create(
                        id=self.key,
                        shop_id=FIRST,
                        actor=actor,
                        line_count=1,
                        total_cents=1,
                    )
                    PurchaseLine.objects.create(
                        shop_id=FIRST,
                        purchase=order,
                        product=product,
                        position=1,
                        unit=unit,
                        quantity=Decimal(1),
                        cost_cents=1,
                    )

    def test_exact_totals_above_web_integer_bound_and_bad_key(self) -> None:
        with self.assertRaises(ValueError):
            place_order(OWNER, FIRST, UUID(int=9), None, [self.line])
        lines = [
            {
                **line,
                "cost_cents": "9007199254740991",
                "quantity_thousandths": "9007199254740991",
            }
            for line in (self.line, self.extra)
        ]
        place_order(OWNER, FIRST, self.key, None, lines)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            order = Purchase.objects.get(shop_id=FIRST, pk=self.key)
            self.assertEqual(order.total_cents, 18014398509481982)
            self.assertEqual(
                PurchaseLine.objects.get(
                    shop_id=FIRST, purchase=order, product=self.product
                ).quantity,
                Decimal("9007199254740.991"),
            )
