# task.md: Shop bookkeeping system

Follow `AGENTS.md`. Do tasks in order. Verify every GATE and continue automatically on documented success.

## 1. Goal
A shopkeeper can record sales, stock, purchases, expenses, debts, and M-Pesa activity
on a phone or in a browser, in English or Swahili, and see true profit, cash, and stock.

## 2. Assumptions (working defaults; record changes in docs/decisions/)
1. Country is Kenya, currency KES, timezone Africa/Nairobi.
2. Android first, plus web. iOS is out of scope.
3. One owner may have several shops; each shop may have attendants.
4. Connectivity is unreliable and phones are low-end. Core recording works offline.
5. Card payments, payroll, and KRA tax filing are out of scope.

## 3. Product decisions
### Sales recording is required
Profit cannot be computed without knowing what was sold. Provide:
- Quick sale: tap items or enter an amount, choose cash / M-Pesa / credit. Under 10 seconds.
- Stock count: for shops that skip per-sale entry, the difference between counts
  (opening + received - closing) estimates quantity sold. Label it "estimated" everywhere.
Unitemised amount sales count as revenue with unknown cost. Reports must show their share
and must not present profit as exact when they exist.

### M-Pesa
| Source | v1 | Later |
|---|---|---|
| Any account | manual entry; paste confirmation SMS | |
| Statement | upload official statement file | |
| Till / Paybill | the two above | Daraja C2B callbacks (Phase 7) |
| Agent float | agent log: deposit, withdrawal, float, cash, commission | |
No reading of the phone's SMS inbox in v1.

### Customers
v1: customer list, debts, repayments, and shareable receipts/statements/reminders through the
phone's share sheet (WhatsApp, SMS). The shopkeeper presses send. No customer login.
Phase 8 (optional): in-app messaging and customer portal.

### Accounting definitions (test these exactly)
- Revenue = completed sales - returns. Credit sales count on the sale date.
- COGS = quantity sold x weighted average cost at the time the server applies the sale.
- Gross profit = revenue - COGS.
- Net profit = gross profit - operating expenses - stock losses + other income (incl. M-Pesa commission).
- Cash flow = money actually in - money actually out, by account (cash, M-Pesa, bank).
- Debt repayment is cash flow, not new revenue.
- Stock purchase is not an expense until the goods are sold.
- Owner withdrawals and capital are neither expense nor income.
- Agent deposits/withdrawals move float and cash; they are not revenue.
- Stock may go negative (offline sales); flag it, never block the sale.
- When average cost is unknown, mark COGS unknown. Never treat it as zero.
- Rounding: half-up to the cent, applied once per line.

## 4. Data model (minimum)
User, Shop, Membership(role), Device, Product(sw/en names, unit, barcode, sell price,
reorder level), StockMovement, Supplier, Purchase, PurchaseLine, Sale, SaleLine, Return,
Account, LedgerEntry, Expense, Customer, DebtEntry, MpesaTransaction(code unique per shop),
AgentLog, ReceiptImage, ReceiptDraft, SyncOperation(idempotency key), AuditEvent.

Ledger is double-entry: each event creates balanced entries; a database check or service test
proves debits equal credits.

## 5. Tasks

### Phase 0: Plan safely
**T0. Design and threat model**
- [x] `docs/threat-model.md`: assets, actors (outsider, another shop, dishonest attendant,
      stolen phone, forged M-Pesa message/callback, malicious upload), data flows, controls,
      public endpoint list.
- [x] `docs/decisions/`: architecture, offline sync, accounting rules, auth.
- [x] Data model diagram and API outline.
- [x] Put unknowns in `docs/questions.md`.
Done when: each threat maps to a control and to the task that tests it.
**GATE 0: verify all T0 deliverables and trace each threat to a control and test task.**

### Phase 1: Foundation
**T1. Repository, tooling, CI**
- [ ] Django + Flutter skeletons, Docker Compose (Postgres, Redis), Makefile.
- [ ] `make check`: ruff, mypy, pytest, `dart format --set-exit-if-changed`, `flutter analyze`,
      `flutter test`, Bandit, Semgrep, pip-audit, OSV-Scanner, Gitleaks.
- [ ] GitHub Actions runs `make check` with read-only token; actions pinned by commit SHA.
- [x] Django production settings pass `manage.py check --deploy`.
Tests: health endpoint; a planted fake secret is caught (then removed, never committed).

**T1-AUDIT. First security audit**
- [ ] Review settings, CORS, headers, secrets, containers (non-root), CI permissions, dependencies.
- [ ] Write `docs/audits/01.md`: finding, severity, evidence, fix, retest result.
- [ ] Fix all Critical and High findings; list others with a target task.

**T2. Accounts and login**
- [ ] Custom user model keyed by normalised phone number.
- [ ] OTP through an `SmsProvider` interface (console fake in development): hashed, expiring,
      single-use, attempt-limited, rate-limited per phone and IP; no account enumeration.
- [ ] Sessions per AGENTS.md; logout; revoke device; app PIN lock.
Tests: expired, reused, brute-forced, rate-limited, revoked token.

**T3. Shops, roles, isolation**
- [ ] Owner and attendant roles. Attendant: sales and stock receiving; no profit, cost,
      exports, deletions, or staff management.
- [ ] Scoped querysets plus PostgreSQL row-level security; app DB user cannot bypass it.
- [ ] Append-only AuditEvent for sensitive actions.
Tests: a permission matrix run against every endpoint; shop A can never read or write shop B.
A new endpoint without a matrix entry fails the build.

**T4. Language and app shell**
- [ ] en/sw localization, language switch, KES and date formatting, navigation, large touch targets.
- [ ] Empty, loading, offline, and error states.
Tests: missing translation key fails the build; widget tests in both languages; small screen.
**GATE 1: audit `docs/audits/02.md` of T2-T4, then verify the results and resolve all Critical and High findings.**

### Phase 2: Stock
**T5. Products**
- [ ] Add, edit, archive, search, photo, barcode scan, CSV import with preview and row errors.
Tests: duplicates, bad prices, oversized file, spreadsheet formula injection on export.

**T6. Purchases and stock movements**
- [ ] Suppliers; receive goods; weighted average cost; adjustments with reason (damage, theft,
      expiry, count); low-stock list.
Tests: hand-calculated cost examples; concurrent updates; reversal restores stock and value.

### Phase 3: Money
**T7. Ledger** — accounts, balanced entries, reversals, opening balances.
Tests: property-based test that any sequence of events stays balanced.

**T8. Sales and returns** — quick sale, split payment, credit sale, discount, return, receipt.
Tests: totals recalculated server-side; duplicate submit creates one sale; unknown cost path.

**T9. Expenses, owner money, daily cash close** — categories, expected vs counted cash,
shortage/overage record.

**T10. Offline and sync**
- [ ] Local Drift database, encrypted; outbox of idempotent operations; server applies in
      order received; per-item accept/reject with visible reason; retry with backoff.
- [ ] Logout or device revocation: warn about unsent records before wiping.
- [ ] Web offline: decide and document what is supported; do not promise what is untested.
Tests: duplicate delivery, out-of-order, crash mid-sync, two devices selling the same item,
wrong device clock, permission removed while offline. No record lost or doubled.
**GATE 2: audit `docs/audits/03.md` of money and sync, then verify the results and resolve all Critical and High findings.**

### Phase 4: M-Pesa and debts
**T11. M-Pesa manual, paste, statement import**
- [ ] Parsers for English and Swahili confirmation messages and official statements, built from
      redacted real samples supplied by the owner. If absent, record the blocker and defer the parsers. Never invent formats.
- [ ] Preview before saving; dedupe by transaction code; mark source as
      manual / pasted / statement / verified. Pasted text is never "verified".
- [ ] Match to sale, debt, expense, or transfer. Statement passwords are never stored.
Tests: malformed, altered, duplicate, unknown format, reversal message.

**T12. Agent log** — deposits, withdrawals, float and cash balances, commission, daily reconcile.

**T13. Customers and debts** — balances, repayments, optional due dates, credit limit,
share text in en/sw, consent note, delete/anonymise customer while keeping ledger integrity.

### Phase 5: Insight and receipts
**T14. Reports** — daily/weekly/monthly profit and loss, cash flow, stock value, debts,
best sellers, slow and dead stock (days without sale), low stock, M-Pesa reconciliation.
CSV and PDF export for owners.
Tests: one seeded month with hand-calculated expected figures in `server/tests/fixtures`;
day boundaries in Africa/Nairobi.

**T15. Receipt and order photos**
- [ ] Capture, upload securely, `OcrProvider` interface, extract to an editable DRAFT.
- [ ] Nothing changes stock or money until the user confirms. Manual entry always works.
- [ ] Before choosing a real OCR service: present cost, data handling, and accuracy on the
      owner's sample receipts, and retain the manual fallback unless separately authorized. Require user consent before sending images out.
Tests: non-image disguised as image, huge image, hostile text in image, wrong totals,
provider timeout.
**GATE 3: audit `docs/audits/04.md`, then verify the results and resolve all Critical and High findings.**

### Phase 6: Hardening and pilot
**T16. Privacy and compliance** — privacy notice (en/sw), data inventory, retention, export
and deletion, breach runbook. List questions on the Kenya Data Protection Act 2019 and ODPC
registration for a lawyer. State in the app that it does NOT issue KRA eTIMS invoices.

**T17. Full security audit (run in a NEW session)**
- [ ] Test against OWASP ASVS Level 2 (server), OWASP MASVS (app), and API Security Top 10.
- [ ] OWASP ZAP scan against a local/staging instance only.
- [ ] Inspect the release APK and web bundle for secrets.
- [ ] `docs/audits/final.md`. Zero open Critical or High.

**T18. Operations** — staging deploy plan, TLS, secret store, encrypted backups, a tested
restore, error monitoring without personal data, rollback, dependency update process.

**T19. Pilot** — usability script in Swahili and English, feedback form, 3-5 shops running
alongside their paper records for 2 weeks, discrepancy log.
**GATE 4: independent human penetration test and documented release readiness before wider release. No automatic release.**

### Phase 7 (after pilot): Daraja C2B
Precondition: a pilot shop with its own Till/Paybill and approved production access.
- [ ] Verify current Daraja documentation first. Sandbox only until approved.
- [ ] Per-shop credentials encrypted at rest.
- [ ] Treat every callback as untrusted: HTTPS, unguessable path, source restrictions if
      Safaricom documents them, amount and shortcode validation, idempotency on transaction ID,
      confirm through the status query before marking "verified".
- [ ] Reconciliation job for missed callbacks.
Tests: forged, replayed, delayed, duplicate, wrong-shop callbacks.

### Phase 8 (only if pilot users ask)
In-app messaging, customer portal, push notifications, eTIMS integration, attendant analytics.
Each needs its own design, threat model update, and documented verification.

## 6. Release acceptance
- A sale can be recorded offline and appears once after sync.
- Seeded-month report figures match hand calculations to the cent.
- No cross-shop access in the permission matrix.
- Every screen works in en and sw; Swahili reviewed by a fluent speaker.
- Backup restore demonstrated.
- No open Critical or High findings.
