"""Sale, stock, journal and audit must commit together under the app login."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction
from psycopg.errors import CheckViolation, InsufficientPrivilege

from audit.models import AuditEvent
from catalog.changes import change_product
from catalog.creation import create_product
from catalog.creation_checks import details
from customers.credit import create_customer
from customers.models import DebtEntry
from ledger.models import JournalRecord, LedgerEntry
from purchases.models import StockMovement
from purchases.orders import place_order
from purchases.receiving import receive_order
from shops.creation import RequestConflict
from shops.permissions import Action
from shops.runtime_checks import FIRST, OWNER, STAFF, THIRD
from shops.scope import ShopNotVisible, shop_scope

from .amounts import record_amount
from .models import Sale, SaleLine
from .posting import record_items
from .receipts import receipt


class ItemPostingTests(TestCase):
    def setUp(self) -> None:
        self.a = create_product(OWNER, FIRST, details())
        self.b = create_product(OWNER, FIRST, details())
        self.key = uuid4()
        self.first = {
            "product_id": str(self.a),
            "unit": "kg",
            "quantity_thousandths": "1500",
            "discount_cents": "0",
        }
        self.second = {
            **self.first,
            "product_id": str(self.b),
            "quantity_thousandths": "500",
        }
        line = {
            "product_id": str(self.a),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "cost_cents": "101",
        }
        order = place_order(OWNER, FIRST, uuid4(), None, [line])
        receive_order(OWNER, FIRST, uuid4(), order)

    def test_credit_sale_replays_once_with_cost_debt_and_private_receipt(self) -> None:
        customer = create_customer(OWNER, FIRST, uuid4(), "Private")
        items = [{**self.first, "discount_cents": "1"}, self.second]
        for rows in (items, items[::-1]):
            self.assertEqual(
                record_items(
                    OWNER,
                    FIRST,
                    self.key,
                    rows,
                    cash=100,
                    mpesa=199,
                    credit=4800,
                    customer_id=customer,
                ),
                self.key,
            )
        alternate = create_customer(OWNER, FIRST, uuid4(), "Private")
        for key, cash, credit in ((alternate, 100, 4800), (customer, 101, 4799)):
            with self.assertRaises(RequestConflict):
                record_items(
                    OWNER,
                    FIRST,
                    self.key,
                    items,
                    cash=cash,
                    mpesa=199,
                    credit=credit,
                    customer_id=key,
                )
        with self.assertRaises(RequestConflict):
            record_items(OWNER, FIRST, self.key, items, cash=5099)
        data = receipt(OWNER, FIRST, self.key)
        self.assertEqual(data["kind"], "item_credit")
        self.assertEqual((data["total_cents"], data["credit_cents"]), ("5099", "4800"))
        self.assertNotIn(str(customer), str(data))
        self.assertNotIn("Private", str(data))
        with self.assertRaises(ShopNotVisible):
            receipt(STAFF, FIRST, self.key)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            sale = Sale.objects.get(pk=self.key, shop_id=FIRST)
            debt = DebtEntry.objects.get(pk=self.key, shop_id=FIRST)
            self.assertEqual(
                (debt.customer_id, debt.cents, debt.occurred_at),
                (customer, 4800, sale.created_at),
            )
            entries = LedgerEntry.objects.filter(shop_id=FIRST, journal_id=self.key)
            self.assertCountEqual(
                entries.values_list("account__kind", "debit_cents", "credit_cents"),
                [
                    ("cash", 100, 0),
                    ("mpesa", 199, 0),
                    ("receivable", 4800, 0),
                    ("sales", 0, 5099),
                    ("cogs", 152, 0),
                    ("inventory", 0, 152),
                ],
            )
            self.assertEqual(
                JournalRecord.objects.get(shop_id=FIRST, pk=self.key).line_count, 6
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, sale_line__sale_id=self.key
                ).count(),
                2,
            )
            self.assertIsNone(
                SaleLine.objects.get(
                    shop_id=FIRST, sale_id=self.key, product_id=self.b
                ).cost_cents
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST, subject_id=self.key, action="RECORD_SALE"
                ).count(),
                1,
            )

    def test_full_credit_race_creates_one_debt_and_one_movement(self) -> None:
        customer = create_customer(OWNER, FIRST, uuid4(), "Test")
        gate = Barrier(2, timeout=10)

        def post() -> UUID:
            try:
                gate.wait()
                return record_items(
                    OWNER,
                    FIRST,
                    self.key,
                    [self.second],
                    credit=1275,
                    customer_id=customer,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(max_workers=2) as pool:
            tasks = [pool.submit(post) for _ in range(2)]
            self.assertEqual(
                [task.result(timeout=15) for task in tasks], [self.key, self.key]
            )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertEqual(
                DebtEntry.objects.get(shop_id=FIRST, pk=self.key).cents, 1275
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, sale_line__sale_id=self.key
                ).count(),
                1,
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(
                    shop_id=FIRST, journal_id=self.key
                ).values_list("account__kind", "debit_cents", "credit_cents"),
                [("receivable", 1275, 0), ("sales", 0, 1275)],
            )

    def test_credit_scope_and_tender_failures_leave_no_posting(self) -> None:
        local = create_customer(OWNER, FIRST, uuid4(), "Local")
        foreign = create_customer(OWNER, THIRD, uuid4(), "Other")
        with self.assertRaises(ShopNotVisible):
            record_items(
                OWNER, FIRST, self.key, [self.second], credit=1275, customer_id=foreign
            )
        with self.assertRaises(PermissionError):
            record_items(
                STAFF, FIRST, self.key, [self.second], credit=1275, customer_id=local
            )
        for credit, key in ((1274, local), (1276, local), (1275, None), (True, local)):
            with self.assertRaises(ValueError):
                record_items(
                    OWNER,
                    FIRST,
                    self.key,
                    [self.second],
                    credit=credit,
                    customer_id=key,
                )
        for user, key in ((STAFF, local), (OWNER, foreign)):
            with shop_scope(user, FIRST, Action.RECORD_SALE) as actor:
                with (
                    self.assertRaises(ProgrammingError) as denied,
                    transaction.atomic(),
                ):
                    Sale.objects.create(
                        id=self.key,
                        shop_id=FIRST,
                        actor=actor,
                        items=[self.second],
                        cash_cents=0,
                        mpesa_cents=0,
                        credit_cents=1275,
                        customer_id=key,
                    )
                self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
        with shop_scope(OWNER, FIRST, Action.RECORD_SALE) as actor:
            with self.assertRaises(IntegrityError) as mismatch, transaction.atomic():
                Sale.objects.create(
                    id=self.key,
                    shop_id=FIRST,
                    actor=actor,
                    items=[self.second],
                    cash_cents=0,
                    mpesa_cents=0,
                    credit_cents=1274,
                    customer_id=local,
                )
            cause = mismatch.exception.__cause__
            if not isinstance(cause, CheckViolation):
                self.fail("Expected a database check violation")
            self.assertEqual(cause.diag.constraint_name, "sale_tender")
            self.assertFalse(Sale.objects.filter(shop_id=FIRST, pk=self.key).exists())
            self.assertFalse(
                StockMovement.objects.filter(shop_id=FIRST, product_id=self.b).exists()
            )
            self.assertFalse(
                DebtEntry.objects.filter(shop_id=FIRST, pk=self.key).exists()
            )
            self.assertFalse(
                JournalRecord.objects.filter(shop_id=FIRST, pk=self.key).exists()
            )

    def test_attendant_mixed_cost_negative_replay_and_reprice(self) -> None:
        for items in ([self.first, self.second], [self.second, self.first]):
            self.assertEqual(
                record_items(STAFF, FIRST, self.key, items, cash=100, mpesa=5000),
                self.key,
            )
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE):
            self.assertTrue(Sale.objects.filter(shop_id=FIRST, pk=self.key).exists())
            self.assertFalse(
                SaleLine.objects.filter(shop_id=FIRST, sale_id=self.key).exists()
            )
            self.assertFalse(StockMovement.objects.filter(shop_id=FIRST).exists())
            self.assertFalse(JournalRecord.objects.filter(shop_id=FIRST).exists())
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            lines = SaleLine.objects.filter(shop_id=FIRST, sale_id=self.key)
            self.assertEqual(lines.count(), 2)
            self.assertEqual(lines.get(product_id=self.a).cost_cents, 152)
            self.assertIsNone(lines.get(product_id=self.b).cost_cents)
            moves = StockMovement.objects.filter(
                shop_id=FIRST, sale_line__sale_id=self.key
            )
            self.assertEqual(moves.count(), 2)
            self.assertEqual(
                moves.get(product_id=self.a).after_quantity, Decimal("-0.5")
            )
            entries = LedgerEntry.objects.filter(shop_id=FIRST, journal_id=self.key)
            self.assertCountEqual(
                entries.values_list("account__kind", "debit_cents", "credit_cents"),
                [
                    ("cash", 100, 0),
                    ("mpesa", 5000, 0),
                    ("sales", 0, 5100),
                    ("cogs", 152, 0),
                    ("inventory", 0, 152),
                ],
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST,
                    subject_id=self.key,
                    action="RECORD_SALE",
                    reason="POSTED",
                ).count(),
                1,
            )
        change_product(
            OWNER,
            FIRST,
            self.a,
            {**details(), "version": "1", "sell_price_cents": "101"},
        )
        record_items(
            STAFF, FIRST, self.key, [self.first, self.second], cash=100, mpesa=5000
        )
        new = record_items(
            STAFF,
            FIRST,
            uuid4(),
            [{**self.first, "quantity_thousandths": "500"}],
            cash=51,
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertEqual(
                SaleLine.objects.get(shop_id=FIRST, sale_id=new).cost_cents, 51
            )
        with self.assertRaises(RequestConflict):
            record_items(STAFF, FIRST, self.key, [self.first, self.second], cash=5100)
        with self.assertRaises(RequestConflict):
            record_items(
                OWNER, FIRST, self.key, [self.first, self.second], cash=100, mpesa=5000
            )

    def test_discount_residual_and_append_only(self) -> None:
        row = {**self.first, "quantity_thousandths": "500", "discount_cents": "75"}
        with self.assertRaises(PermissionError):
            record_items(STAFF, FIRST, self.key, [row], cash=1200)
        for cost in (51, 50):
            key = record_items(OWNER, FIRST, uuid4(), [row], cash=1200)
            with shop_scope(OWNER, FIRST, Action.VIEW_COST):
                line = SaleLine.objects.get(shop_id=FIRST, sale_id=key)
                self.assertEqual((line.revenue_cents, line.cost_cents), (1200, cost))
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    SaleLine.objects.filter(shop_id=FIRST, pk=line.pk).update(
                        cost_cents=1
                    )
                with self.assertRaises(ProgrammingError), transaction.atomic():
                    Sale.objects.filter(shop_id=FIRST, pk=key).update(cash_cents=1)

    def test_mismatch_foreign_and_invalid_leave_no_effects(self) -> None:
        with self.assertRaises(ValueError):
            record_items(STAFF, FIRST, self.key, [self.first, self.second], cash=5099)
        with self.assertRaises(ShopNotVisible):
            record_items(STAFF, THIRD, self.key, [self.first], cash=3825)
        foreign = create_product(OWNER, THIRD, details())
        with self.assertRaises(ShopNotVisible):
            record_items(
                STAFF,
                FIRST,
                self.key,
                [self.first, {**self.second, "product_id": str(foreign)}],
                cash=5100,
            )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(Sale.objects.filter(shop_id=FIRST, pk=self.key).exists())
            self.assertFalse(
                JournalRecord.objects.filter(shop_id=FIRST, pk=self.key).exists()
            )
            self.assertEqual(
                StockMovement.objects.filter(shop_id=FIRST, product_id=self.a).count(),
                1,
            )

    def test_database_rejects_direct_discount_and_malformed_items(self) -> None:
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE) as actor:
            cases: tuple[list[dict[str, str]], ...] = (
                [],
                [{}],
                [{**self.first, "discount_cents": "1"}],
                [{**self.first, "cost_cents": "0"}],
                [self.first, self.first],
            )
            for items in cases:
                with (
                    self.assertRaises((IntegrityError, ProgrammingError)),
                    transaction.atomic(),
                ):
                    Sale.objects.create(
                        id=self.key,
                        actor=actor,
                        shop_id=FIRST,
                        items=items,
                        cash_cents=3824
                        if items
                        and "discount_cents" in items[0]
                        and items[0]["discount_cents"] == "1"
                        else 3825,
                        mpesa_cents=0,
                    )

    def test_simultaneous_sales_use_successive_snapshots(self) -> None:
        barrier = Barrier(2)

        def submit() -> UUID:
            try:
                barrier.wait(timeout=5)
                return record_items(
                    STAFF,
                    FIRST,
                    uuid4(),
                    [{**self.first, "quantity_thousandths": "500"}],
                    mpesa=1275,
                )
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            ids = [
                f.result(timeout=10) for f in [pool.submit(submit) for _ in range(2)]
            ]
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertCountEqual(
                SaleLine.objects.filter(shop_id=FIRST, sale_id__in=ids).values_list(
                    "cost_cents", flat=True
                ),
                [50, 51],
            )
            final = StockMovement.objects.get(
                shop_id=FIRST, product_id=self.a, sequence=3
            )
            self.assertEqual((final.after_quantity, final.after_cents), (Decimal(0), 0))

    def test_unknown_only_and_invalid_requests(self) -> None:
        for key, cash in (
            (UUID(int=0), 1275),
            (self.key, True),
            (self.key, 0),
            (self.key, 2**63),
        ):
            with self.assertRaises(ValueError):
                record_items(STAFF, FIRST, key, [self.second], cash=cash)
        with self.assertRaises(RequestConflict):
            record_items(
                STAFF, FIRST, self.key, [{**self.second, "unit": "box"}], cash=1275
            )
        record_items(STAFF, FIRST, self.key, [self.second], cash=1275)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertIsNone(
                SaleLine.objects.get(shop_id=FIRST, sale_id=self.key).cost_cents
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(
                    shop_id=FIRST, journal_id=self.key
                ).values_list("account__kind", flat=True),
                ["cash", "sales"],
            )
            self.assertEqual(
                JournalRecord.objects.get(shop_id=FIRST, pk=self.key).line_count, 2
            )

    def test_collision_with_amount_journal_rolls_back_stock(self) -> None:
        record_amount(OWNER, FIRST, self.key, 3825, cash=3825)
        with self.assertRaises(RequestConflict):
            record_items(OWNER, FIRST, self.key, [self.first], cash=3825)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.assertFalse(Sale.objects.filter(shop_id=FIRST, pk=self.key).exists())
            self.assertFalse(
                SaleLine.objects.filter(shop_id=FIRST, sale_id=self.key).exists()
            )
            self.assertEqual(
                StockMovement.objects.filter(shop_id=FIRST, product_id=self.a).count(),
                1,
            )
