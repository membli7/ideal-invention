# Shop records

Every entity has a UUID primary key. All business rows also have a required shop_id,
omitted from most boxes for readability. Users and login devices are global. Each
shop request also requires current membership. Enforce same-shop references, including indirect links. Amount
fields are integer cents. Quantity fields have three decimal places. All times are UTC.

```mermaid
erDiagram
    User {
        uuid id PK
        string phone_normalized
    }
    Shop {
        uuid id PK
        string name
    }
    Membership {
        uuid id PK
        string role
    }
    Device {
        uuid id PK
        timestamp created_at
        timestamp expires_at
        timestamp revoked_at
    }
    Product {
        uuid id PK
        string name_sw
        string name_en
        string unit
        string barcode
        bigint sell_cents
        decimal reorder_qty
    }
    ProductPhoto {
        uuid id PK
        uuid shop_id FK
        uuid actor_id FK
        uuid product_id FK
        uuid request_id
        bigint base_version
        string digest
        binary jpeg
    }
    StockMovement {
        uuid id PK
        string reason
        decimal delta_qty
        bigint value_cents
    }
    Supplier {
        uuid id PK
        string name
    }
    Purchase {
        uuid id PK
        timestamp received_at
    }
    PurchaseLine {
        uuid id PK
        decimal received_qty
        bigint cost_cents
    }
    Sale {
        uuid id PK
        timestamp completed_at
        bigint total_cents
    }
    SaleLine {
        uuid id PK
        decimal sold_qty
        bigint net_cents
        bigint cost_cents
        string cost_status
    }
    Return {
        uuid id PK
        string reason
        bigint refund_cents
    }
    ReturnLine {
        uuid id PK
        decimal returned_qty
    }
    Payment {
        uuid id PK
        bigint amount_cents
    }
    Account {
        uuid id PK
        string kind
    }
    Journal {
        uuid id PK
        uuid source_id
        uuid reversal_id
    }
    LedgerEntry {
        uuid id PK
        bigint debit_cents
        bigint credit_cents
    }
    Expense {
        uuid id PK
        string category
        bigint amount_cents
    }
    Customer {
        uuid id PK
        string display_name
    }
    DebtEntry {
        uuid id PK
        bigint delta_cents
        timestamp due_at
    }
    MpesaTransaction {
        uuid id PK
        string code
        string source
        bigint amount_cents
    }
    AgentLog {
        uuid id PK
        string kind
        bigint cash_cents
        bigint float_cents
        bigint commission_cents
    }
    ReceiptImage {
        uuid id PK
        string storage_key
    }
    ReceiptDraft {
        uuid id PK
        string status
    }
    SyncOperation {
        uuid id PK
        uuid operation_id
        string status
    }
    AuditEvent {
        uuid id PK
        string action
        timestamp occurred_at
    }
    User ||--o{ Membership : holds
    Shop ||--o{ Membership : grants
    User ||--o{ Device : registers
    Device ||--o{ SyncOperation : submits
    Membership ||--o{ AuditEvent : triggers
    Supplier o|--o{ Purchase : supplies
    Purchase ||--|{ PurchaseLine : includes
    Product ||--o{ ProductPhoto : illustrates
    Membership ||--o{ ProductPhoto : uploads
    Product ||--o{ PurchaseLine : received
    Product ||--o{ StockMovement : tracks
    PurchaseLine o|--o{ StockMovement : adds
    Sale ||--|{ SaleLine : includes
    Product o|--o{ SaleLine : identifies
    SaleLine o|--o{ StockMovement : removes
    Sale ||--o{ Return : reverses
    Return ||--|{ ReturnLine : contains
    SaleLine ||--o{ ReturnLine : references
    Customer o|--o{ Sale : buys
    Customer ||--o{ DebtEntry : owes
    Sale o|--o{ DebtEntry : creates
    Sale o|--o{ Payment : settles
    Account ||--o{ Payment : receives
    Account ||--o{ LedgerEntry : records
    Journal ||--|{ LedgerEntry : balances
    Shop ||--o{ Journal : owns
    Shop ||--o{ Expense : incurs
    Shop ||--o{ AgentLog : reconciles
    Shop ||--o{ MpesaTransaction : imports
    MpesaTransaction o|--o| Payment : matches
    ReceiptImage ||--o{ ReceiptDraft : produces
    ReceiptDraft o|--o| Purchase : confirms
```

Unique pairs within a shop include member user, nonblank barcode, M-Pesa code and
operation UUID. Each journal identifies its source type and ID and optional original
journal. Require at least two lines, one positive side per line and equal totals before
commit. Link stock movements to one source, including returns and adjustments.
Use a null cost plus explicit status for unvalued lines, and a null product only for
unitemised lines. Customer anonymisation retains stable accounting references.
M-Pesa matching may instead link to a repayment, expense or transfer. Enforce a single
settlement target and prohibit double posting. Keep original postings immutable.
