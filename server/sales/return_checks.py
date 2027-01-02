"""Run against forced row security as shop_app."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction
from psycopg.errors import InsufficientPrivilege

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

from .models import ItemReturn, SaleLine
from .posting import record_items
from .refunds import record_discarded_return, record_resalable_return


class ReturnTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        row = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
        }
        order = place_order(OWNER, FIRST, uuid4(), None, [{**row, "cost_cents": "101"}])
        receive_order(OWNER, FIRST, uuid4(), order)
        self.sale = record_items(
            OWNER,
            FIRST,
            uuid4(),
            [{**row, "discount_cents": "49"}],
            cash=1000,
            mpesa=1501,
        )
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            self.line = SaleLine.objects.get(shop_id=FIRST, sale_id=self.sale).pk

    def refund(self, key: UUID) -> UUID:
        return record_discarded_return(
            OWNER, FIRST, key, self.line, Decimal("0.5"), cash=1000, mpesa=251
        )

    def mixed_credit_line(self) -> SaleLine:
        customer = create_customer(OWNER, FIRST, uuid4(), "Buyer")
        item = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
            "discount_cents": "0",
        }
        key = record_items(
            OWNER, FIRST, uuid4(), [item], cash=1275, credit=1275, customer_id=customer
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            return SaleLine.objects.get(shop_id=FIRST, sale_id=key)

    def test_paid_refunds_reject_mixed_credit(self) -> None:
        # Half of this line fits the paid tender exactly, even though the
        # original sale has a receivable. No debt reversal is available yet.
        for operation in (record_discarded_return, record_resalable_return):
            line = self.mixed_credit_line()
            with (
                self.subTest(operation=operation.__name__),
                self.assertRaises(RequestConflict),
            ):
                operation(OWNER, FIRST, uuid4(), line.pk, Decimal("0.5"), cash=1275)

    def test_direct_refund_insert_rejects_mixed_credit(self) -> None:
        line = self.mixed_credit_line()
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER) as actor:
            with self.assertRaises(ProgrammingError) as denied, transaction.atomic():
                ItemReturn.objects.create(
                    id=uuid4(),
                    shop_id=FIRST,
                    actor=actor,
                    line=line,
                    quantity=Decimal("0.5"),
                    cash_cents=1275,
                    mpesa_cents=0,
                    cost_cents=51,
                )
            self.assertIsInstance(denied.exception.__cause__, InsufficientPrivilege)
            self.assertFalse(
                ItemReturn.objects.filter(shop_id=FIRST, line_id=line.pk).exists()
            )
            debt = DebtEntry.objects.get(shop_id=FIRST, pk=line.sale_id)
            self.assertEqual(debt.cents, 1275)

    def test_original_values_replay_residual_and_no_restock(self) -> None:
        change_product(
            OWNER,
            FIRST,
            self.product,
            {**details(), "version": "1", "sell_price_cents": "9999"},
        )
        key, last = uuid4(), uuid4()
        self.assertEqual(self.refund(key), key)
        with self.assertRaises(RequestConflict):
            record_discarded_return(
                OWNER, FIRST, key, self.line, Decimal("0.5"), mpesa=1250
            )
        with self.assertRaises(ValueError):
            record_discarded_return(
                OWNER, FIRST, last, self.line, Decimal("0.5"), cash=1, mpesa=1249
            )
        record_discarded_return(
            OWNER, FIRST, last, self.line, Decimal("0.5"), mpesa=1250
        )
        self.assertEqual(self.refund(key), key)
        with self.assertRaises(ValueError):
            self.refund(uuid4())
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            rows = ItemReturn.objects.filter(shop_id=FIRST, line_id=self.line)
            self.assertEqual(rows.count(), 2)
            self.assertEqual(rows.get(pk=key).cost_cents, 51)
            self.assertEqual(rows.get(pk=last).cost_cents, 50)
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", "debit_cents", "credit_cents"
                ),
                [("sales_returns", 1251, 0), ("cash", 0, 1000), ("mpesa", 0, 251)],
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, product_id=self.product
                ).count(),
                2,
            )
            self.assertEqual(
                AuditEvent.objects.filter(
                    shop_id=FIRST, subject_id=key, reason="POSTED"
                ).count(),
                1,
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                rows.update(cash_cents=0)
        with shop_scope(STAFF, FIRST, Action.RECORD_SALE):
            self.assertFalse(ItemReturn.objects.filter(shop_id=FIRST, pk=key).exists())

    def test_scope_and_posting_failures_are_atomic(self) -> None:
        with self.assertRaises(PermissionError):
            record_discarded_return(
                STAFF, FIRST, uuid4(), self.line, Decimal(1), cash=1000, mpesa=1501
            )
        with self.assertRaises(ShopNotVisible):
            record_discarded_return(
                OWNER, THIRD, uuid4(), self.line, Decimal(1), cash=1000, mpesa=1501
            )
        with self.assertRaises(RequestConflict):
            self.refund(self.sale)
        for qty, amount in (
            ("0", 0),
            ("0.5001", 1251),
            ("0.5", 1250),
            ("0.5", True),
            ("1.001", 2501),
        ):
            with self.assertRaises(ValueError):
                record_discarded_return(
                    OWNER, FIRST, uuid4(), self.line, Decimal(qty), mpesa=amount
                )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER) as actor:
            for cost, cash in ((50, 0), (51, 1)):
                with self.assertRaises(IntegrityError), transaction.atomic():
                    ItemReturn.objects.create(
                        id=uuid4(),
                        shop_id=FIRST,
                        actor=actor,
                        line_id=self.line,
                        quantity=Decimal("0.5"),
                        cost_cents=cost,
                        cash_cents=cash,
                        mpesa_cents=1251,
                    )
            self.assertFalse(
                ItemReturn.objects.filter(shop_id=FIRST, line_id=self.line).exists()
            )

    def test_simultaneous_full_returns_have_one_winner(self) -> None:
        gate = Barrier(2)

        def post(key: UUID) -> bool:
            try:
                gate.wait(timeout=10)
                record_discarded_return(
                    OWNER, FIRST, key, self.line, Decimal(1), cash=1000, mpesa=1501
                )
                return True
            except ValueError:
                return False
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            self.assertCountEqual(pool.map(post, [uuid4(), uuid4()]), [True, False])

    def test_unknown_cost_and_zero_cent_share_do_not_create_money(self) -> None:
        product = create_product(OWNER, FIRST, details())
        row = {
            "product_id": str(product),
            "quantity_thousandths": "1000",
            "unit": "kg",
            "discount_cents": "2549",
        }
        sale = record_items(OWNER, FIRST, uuid4(), [row], cash=1)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            line = SaleLine.objects.get(shop_id=FIRST, sale_id=sale).pk
        key = uuid4()
        with self.assertRaises(RequestConflict):
            record_discarded_return(OWNER, FIRST, sale, line, Decimal("0.1"))
        record_discarded_return(OWNER, FIRST, key, line, Decimal("0.1"))
        record_discarded_return(OWNER, FIRST, uuid4(), line, Decimal("0.9"), cash=1)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertIsNone(ItemReturn.objects.get(shop_id=FIRST, pk=key).cost_cents)
            self.assertFalse(
                JournalRecord.objects.filter(shop_id=FIRST, pk=key).exists()
            )
            self.assertTrue(
                AuditEvent.objects.filter(shop_id=FIRST, subject_id=key).exists()
            )

    def test_tender_cap_includes_other_lines_and_denies_direct_staff_writes(
        self,
    ) -> None:
        other = create_product(OWNER, FIRST, details())
        rows = [
            {
                "product_id": str(product),
                "quantity_thousandths": "1000",
                "unit": "kg",
                "discount_cents": "0",
            }
            for product in (self.product, other)
        ]
        sale = record_items(STAFF, FIRST, uuid4(), rows, cash=2550, mpesa=2550)
        with shop_scope(OWNER, FIRST, Action.VIEW_COST):
            lines = SaleLine.objects.filter(shop_id=FIRST, sale_id=sale)
            first = lines.get(product_id=self.product).pk
            second = lines.get(product_id=other).pk
        with (
            shop_scope(STAFF, FIRST, Action.RECORD_SALE) as actor,
            self.assertRaises(ProgrammingError),
            transaction.atomic(),
        ):
            ItemReturn.objects.create(
                id=uuid4(),
                shop_id=FIRST,
                actor=actor,
                line_id=second,
                quantity=Decimal(1),
                cost_cents=None,
                cash_cents=2550,
                mpesa_cents=0,
            )
        record_discarded_return(OWNER, FIRST, uuid4(), first, Decimal(1), cash=2550)
        with self.assertRaises(ValueError):
            record_discarded_return(
                OWNER, FIRST, uuid4(), second, Decimal(1), cash=2550
            )
        key = uuid4()
        record_discarded_return(OWNER, FIRST, key, second, Decimal(1), mpesa=2550)
        with shop_scope(OWNER, THIRD, Action.MANAGE_LEDGER):
            self.assertFalse(ItemReturn.objects.filter(pk=key).exists())
