"""Stock receipt, concurrency and cost isolation under shop_app."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction

from audit.models import AuditEvent
from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OTHER, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .models import PurchaseLine, StockMovement, StockReceipt
from .orders import place_order
from .receiving import receive_order
from .valuation import Stock


class ReceiptTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.line = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "2000",
            "cost_cents": "20000",
        }
        self.first = place_order(OWNER, FIRST, uuid4(), None, [self.line])
        self.second = place_order(
            OWNER,
            FIRST,
            uuid4(),
            None,
            [{**self.line, "quantity_thousandths": "3000", "cost_cents": "45000"}],
        )

    def test_post_once_and_retain_exact_snapshots(self) -> None:
        key = uuid4()
        for _ in range(2):
            self.assertEqual(receive_order(OWNER, FIRST, key, self.first), key)
        for request, order in ((uuid4(), self.first), (key, self.second)):
            with self.assertRaises(RequestConflict):
                receive_order(OWNER, FIRST, request, order)
        receive_order(OWNER, FIRST, uuid4(), self.second)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            a, b = StockMovement.objects.filter(
                shop_id=FIRST, product_id=self.product
            ).order_by("sequence")
            self.assertEqual(
                (
                    a.sequence,
                    a.before_quantity,
                    a.before_cents,
                    a.after_quantity,
                    a.after_cents,
                ),
                (1, Decimal(0), 0, Decimal(2), 20000),
            )
            self.assertEqual(
                (
                    b.sequence,
                    b.before_quantity,
                    b.before_cents,
                    b.after_quantity,
                    b.after_cents,
                ),
                (2, Decimal(2), 20000, Decimal(5), 65000),
            )
            self.assertEqual(
                Stock(b.after_quantity, b.after_cents).cost_for(Decimal(1)), 13000
            )
            self.assertEqual(
                (b.shortfall, b.reconcile_cents, b.unit), (Decimal(0), 0, "kg")
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    subject_id=key, action="RECEIVE_STOCK", reason="RECEIVED"
                ).count(),
                1,
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                StockMovement.objects.filter(pk=a.pk).update(after_cents=0)
            with self.assertRaises(ProgrammingError), transaction.atomic():
                StockMovement.objects.filter(pk=a.pk).delete()
        with self.assertRaises(RequestConflict):
            change_product(
                OWNER, FIRST, self.product, {**details(), "unit": "g", "version": "1"}
            )
        self.assertEqual(
            change_product(
                OWNER,
                FIRST,
                self.product,
                {**details(), "name_en": "Tea leaves", "version": "1"},
            ),
            2,
        )

    def test_foreign_or_unassigned_order_cannot_post_or_reveal_costs(self) -> None:
        key = uuid4()
        for actor, shop in ((OTHER, FIRST), (OWNER, THIRD), (STAFF, FIRST)):
            with self.assertRaises(PermissionError):
                receive_order(actor, shop, key, self.first)
        with self.assertRaises(ShopNotVisible):
            receive_order(OWNER, FIRST, key, uuid4())
        with self.assertRaises(ValueError):
            receive_order(OWNER, FIRST, UUID(int=1), self.first)
        receive_order(OWNER, FIRST, key, self.first)
        for actor, shop in ((STAFF, FIRST), (OWNER, THIRD)):
            with shop_scope(actor, shop, Action.RECEIVE_STOCK) as member:
                self.assertFalse(StockReceipt.objects.filter(pk=key).exists())
                self.assertFalse(
                    StockMovement.objects.filter(product_id=self.product).exists()
                )
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    StockReceipt.objects.create(
                        id=uuid4(), shop_id=FIRST, actor=member, purchase_id=self.second
                    )

    def test_changed_unit_archive_and_overflow_rollback_entire_delivery(self) -> None:
        additional = create_product(OWNER, FIRST, details())
        extra = {**self.line, "product_id": str(additional)}
        batch = place_order(OWNER, FIRST, uuid4(), None, [self.line, extra])
        change_product(
            OWNER, FIRST, additional, {**details(), "unit": "g", "version": "1"}
        )
        with self.assertRaises(RequestConflict):
            receive_order(OWNER, FIRST, uuid4(), batch)
        change_product(
            OWNER,
            FIRST,
            additional,
            {"request_id": str(uuid4()), "version": "2"},
            archive=True,
        )
        with self.assertRaises(RequestConflict):
            receive_order(OWNER, FIRST, uuid4(), batch)
        receive_order(OWNER, FIRST, uuid4(), self.first)
        fresh = create_product(OWNER, FIRST, details())
        overflow = place_order(
            OWNER,
            FIRST,
            uuid4(),
            None,
            [
                {**self.line, "quantity_thousandths": "9007199254740991"},
                {**extra, "product_id": str(fresh)},
            ],
        )
        with self.assertRaises(ValueError):
            receive_order(OWNER, FIRST, uuid4(), overflow)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(
                StockReceipt.objects.filter(purchase_id__in=[batch, overflow]).exists()
            )
            self.assertFalse(
                StockMovement.objects.filter(
                    product_id__in=[fresh, additional]
                ).exists()
            )
            self.assertEqual(
                StockMovement.objects.filter(product_id=self.product).count(), 1
            )

    def test_concurrent_deliveries_and_retries(self) -> None:
        barrier = Barrier(3, timeout=10)

        def post(key: UUID, order: UUID) -> UUID:
            try:
                barrier.wait()
                return receive_order(OWNER, FIRST, key, order)
            finally:
                connections.close_all()

        a, b = uuid4(), uuid4()
        with ThreadPoolExecutor(max_workers=3) as pool:
            jobs = [
                pool.submit(post, key, order)
                for key, order in ((a, self.first), (b, self.second), (a, self.first))
            ]
            self.assertEqual([job.result(timeout=15) for job in jobs], [a, b, a])
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            row = StockMovement.objects.get(
                shop_id=FIRST, product_id=self.product, sequence=2
            )
            self.assertEqual((row.after_quantity, row.after_cents), (Decimal(5), 65000))

    def test_missing_forged_or_unlinked_movements_fail_at_database_boundary(
        self,
    ) -> None:
        for sequence in (0, 1, 2):
            key = uuid4()
            error = ProgrammingError if sequence == 1 else IntegrityError
            with (
                self.assertRaises(error),
                shop_scope(OWNER, FIRST, Action.RECEIVE_STOCK) as member,
            ):
                receipt = StockReceipt.objects.create(
                    id=key, shop_id=FIRST, actor=member, purchase_id=self.first
                )
                if sequence:
                    line = PurchaseLine.objects.get(
                        shop_id=FIRST, purchase_id=self.first
                    )
                    StockMovement.objects.create(
                        shop_id=FIRST,
                        product_id=self.product,
                        receipt=receipt,
                        line=line,
                        unit="kg",
                        sequence=sequence,
                        before_quantity=Decimal(0),
                        before_cents=0,
                        after_quantity=Decimal(2),
                        after_cents=999 if sequence == 1 else 20000,
                        shortfall=Decimal(0),
                        reconcile_cents=0,
                    )
            with shop_scope(OWNER, FIRST, Action.VIEW_AUDIT):
                self.assertFalse(
                    StockReceipt.objects.filter(shop_id=FIRST, pk=key).exists()
                )
                self.assertFalse(
                    AuditEvent.objects.filter(shop_id=FIRST, subject_id=key).exists()
                )

    def test_multiline_receipt_and_replay_after_archive(self) -> None:
        other = create_product(OWNER, FIRST, details())
        line = {
            **self.line,
            "product_id": str(other),
            "quantity_thousandths": "1",
            "cost_cents": "0",
        }
        order = place_order(OWNER, FIRST, uuid4(), None, [line, self.line])
        key = receive_order(OWNER, FIRST, uuid4(), order)
        change_product(
            OWNER,
            FIRST,
            other,
            {"request_id": str(uuid4()), "version": "1"},
            archive=True,
        )
        self.assertEqual(receive_order(OWNER, FIRST, key, order), key)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            rows = StockMovement.objects.filter(shop_id=FIRST, receipt_id=key)
            self.assertEqual(rows.count(), 2)
            free = rows.get(product_id=other)
            self.assertEqual(
                (free.after_quantity, free.after_cents), (Decimal("0.001"), 0)
            )
            self.assertEqual(rows.get(product_id=self.product).after_cents, 20000)
