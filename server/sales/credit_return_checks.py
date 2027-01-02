"""Exercise credit returns under forced row security with the application login."""

from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
from threading import Barrier
from unittest import TestCase
from uuid import UUID, uuid4

from django.db import IntegrityError, ProgrammingError, connections, transaction

from audit.models import AuditEvent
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
from .refunds import record_credit_return, record_resalable_return


class CreditReturnPostingTests(TestCase):
    def setUp(self) -> None:
        self.product = create_product(OWNER, FIRST, details())
        self.customer = create_customer(OWNER, FIRST, uuid4(), "Buyer")
        self.row = {
            "product_id": str(self.product),
            "unit": "kg",
            "quantity_thousandths": "1000",
        }
        order = place_order(
            OWNER, FIRST, uuid4(), None, [{**self.row, "cost_cents": "101"}]
        )
        receive_order(OWNER, FIRST, uuid4(), order)
        self.sale = record_items(
            OWNER,
            FIRST,
            uuid4(),
            [{**self.row, "discount_cents": "50"}],
            cash=400,
            mpesa=600,
            credit=1500,
            customer_id=self.customer,
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.line = SaleLine.objects.get(shop_id=FIRST, sale_id=self.sale).pk

    def restore(self, key: UUID) -> UUID:
        return record_credit_return(
            OWNER,
            FIRST,
            key,
            self.line,
            Decimal(1),
            resalable=True,
            cash=400,
            mpesa=600,
            reduction=1500,
        )

    def test_application_cannot_delete_original_debt_after_return(self) -> None:
        self.restore(uuid4())
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            with self.assertRaises(ProgrammingError), transaction.atomic():
                DebtEntry.objects.filter(shop_id=FIRST, pk=self.sale).delete()
            self.assertTrue(
                DebtEntry.objects.filter(shop_id=FIRST, pk=self.sale).exists()
            )

    def test_six_balanced_entries_one_reduction_and_one_restock_on_retry(self) -> None:
        key = uuid4()
        gate = Barrier(2)

        def retry() -> UUID:
            try:
                gate.wait(timeout=10)
                return self.restore(key)
            finally:
                connections.close_all()

        with ThreadPoolExecutor(2) as pool:
            futures = [pool.submit(retry) for _ in range(2)]
            self.assertEqual([f.result() for f in futures], [key, key])
        with self.assertRaises(RequestConflict):
            record_resalable_return(
                OWNER, FIRST, key, self.line, Decimal(1), cash=400, mpesa=600
            )
        with self.assertRaises(RequestConflict):
            record_credit_return(
                OWNER,
                FIRST,
                key,
                self.line,
                Decimal(1),
                resalable=True,
                cash=400,
                mpesa=600,
                reduction=1499,
            )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            reduction = ItemReturn.objects.get(shop_id=FIRST, pk=key)
            self.assertEqual(
                (reduction.debt_id, reduction.debt_cents), (self.sale, 1500)
            )
            debt = DebtEntry.objects.get(shop_id=FIRST, pk=self.sale)
            self.assertEqual((debt.customer_id, debt.cents), (self.customer, 1500))
            self.assertEqual(
                JournalRecord.objects.get(shop_id=FIRST, pk=key).line_count, 6
            )
            self.assertCountEqual(
                LedgerEntry.objects.filter(shop_id=FIRST, journal_id=key).values_list(
                    "account__kind", "debit_cents", "credit_cents"
                ),
                [
                    ("sales_returns", 2500, 0),
                    ("cash", 0, 400),
                    ("mpesa", 0, 600),
                    ("receivable", 0, 1500),
                    ("inventory", 101, 0),
                    ("cogs", 0, 101),
                ],
            )
            move = StockMovement.objects.get(shop_id=FIRST, item_return_id=key)
            self.assertEqual((move.after_quantity, move.after_cents), (Decimal(1), 101))
            self.assertEqual(
                AuditEvent.objects.filter(shop_id=FIRST, subject_id=key).count(), 1
            )
            with self.assertRaises(ProgrammingError), transaction.atomic():
                ItemReturn.objects.filter(shop_id=FIRST, pk=key).update(debt_cents=0)
        with shop_scope(OWNER, THIRD, Action.MANAGE_LEDGER):
            self.assertFalse(ItemReturn.objects.filter(shop_id=THIRD, pk=key).exists())

    def test_debt_then_residual_across_lines_with_unknown_cost(self) -> None:
        extra = create_product(OWNER, FIRST, details())
        row = {**self.row, "discount_cents": "0"}
        sale = record_items(
            OWNER,
            FIRST,
            uuid4(),
            [row, {**row, "product_id": str(extra)}],
            cash=500,
            mpesa=1600,
            credit=3000,
            customer_id=self.customer,
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            lines = SaleLine.objects.filter(shop_id=FIRST, sale_id=sale)
            first = lines.get(product_id=self.product).pk
            second = lines.get(product_id=extra).pk
        record_credit_return(
            OWNER,
            FIRST,
            uuid4(),
            first,
            Decimal(1),
            resalable=False,
            reduction=2550,
            cash=0,
            mpesa=0,
        )
        with self.assertRaises(ValueError):
            record_credit_return(
                OWNER,
                FIRST,
                uuid4(),
                second,
                Decimal("0.5"),
                resalable=True,
                reduction=450,
                cash=501,
                mpesa=324,
            )
        key = uuid4()
        record_credit_return(
            OWNER,
            FIRST,
            key,
            second,
            Decimal("0.5"),
            resalable=True,
            reduction=450,
            cash=500,
            mpesa=325,
        )
        record_credit_return(
            OWNER,
            FIRST,
            uuid4(),
            second,
            Decimal("0.5"),
            resalable=False,
            reduction=0,
            cash=0,
            mpesa=1275,
        )
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            rows = ItemReturn.objects.filter(shop_id=FIRST, debt_id=sale)
            self.assertCountEqual(
                rows.values_list("debt_cents", flat=True), [2550, 450, 0]
            )
            self.assertIsNone(rows.get(pk=key).cost_cents)
            self.assertEqual(
                JournalRecord.objects.get(shop_id=FIRST, pk=key).line_count, 4
            )
            self.assertEqual(
                StockMovement.objects.filter(
                    shop_id=FIRST, item_return_id__in=rows
                ).count(),
                1,
            )

    def test_reject_wrong_scope_and_roll_back_before_retry(self) -> None:
        for user, shop, error in (
            (STAFF, FIRST, PermissionError),
            (OWNER, THIRD, ShopNotVisible),
        ):
            with self.assertRaises(error):
                record_credit_return(
                    user,
                    shop,
                    uuid4(),
                    self.line,
                    Decimal(1),
                    resalable=True,
                    cash=400,
                    mpesa=600,
                    reduction=1500,
                )
        for bad in (True, -1, 1501):
            with self.assertRaises(ValueError):
                record_credit_return(
                    OWNER,
                    FIRST,
                    uuid4(),
                    self.line,
                    Decimal(1),
                    resalable=True,
                    cash=400,
                    mpesa=600,
                    reduction=bad,
                )
        with self.assertRaises(RequestConflict):
            self.restore(self.sale)
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER):
            self.assertFalse(
                ItemReturn.objects.filter(shop_id=FIRST, line_id=self.line).exists()
            )
            self.assertFalse(
                StockMovement.objects.filter(
                    shop_id=FIRST, item_return_id=self.sale
                ).exists()
            )
        self.restore(uuid4())

    def test_database_rejects_wrong_debt_and_premature_cash(self) -> None:
        with shop_scope(OWNER, FIRST, Action.MANAGE_LEDGER) as actor:
            for debt, reduction, cash, error in (
                (uuid4(), 1250, 0, ProgrammingError),
                (self.sale, 1200, 50, IntegrityError),
                (self.sale, 1251, 0, IntegrityError),
            ):
                with self.assertRaises(error), transaction.atomic():
                    ItemReturn.objects.create(
                        id=uuid4(),
                        shop_id=FIRST,
                        actor=actor,
                        line_id=self.line,
                        quantity=Decimal("0.5"),
                        cost_cents=51,
                        cash_cents=cash,
                        mpesa_cents=0,
                        debt_id=debt,
                        debt_cents=reduction,
                    )
            self.assertFalse(
                ItemReturn.objects.filter(shop_id=FIRST, line_id=self.line).exists()
            )
