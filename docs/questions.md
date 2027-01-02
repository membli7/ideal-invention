# Decisions to revisit

| Topic | Working decision | Required evidence |
|---|---|---|
| Kenyan shop assumptions | Android first, web online, KES, Nairobi, several shops per owner | Confirm against pilot workflows in T19 |
| Shared devices and outage duration | Separate encrypted queues, lock on detected revocation, no automatic discard | T2 and T10 test recovery, offline expiry and key loss on low-end phones |
| Attendant receiving and credit | Quantity-only receiving against an assigned order, owner handles unmatched costs and customer credit | T3 and T8 verify role boundaries and pilot usability |
| Item returns on credit | Reduce the debt on that receipt first and record any remaining refund by actual tender | T8 test partial and repeated returns, T13 reconcile repayments, T19 compare with shop practice |
| Counts and stock shortfalls | Separate estimates from booked revenue, flag ambiguous periods and unknown margins | T6 and T14 compare with paper records including returns and losses |
| Late offline sales | Retain both dates, flag suspect clocks and close discrepancies for review | T9 and T10 define corrections across a closed day |
| Statement formats | Manual entry only until redacted real examples exist, no stored passwords | T11 private fixtures for each supported format, never commit customer data |
| OCR and callbacks | Keep fake OCR and disable callbacks | T15 consent and provider evidence, Phase 7 official docs and sandbox prerequisites |
| Privacy and retention | Minimize collection and restrict export, no automatic legal conclusions | T16 qualified review of retention, deletion, ODPC registration and incident duties |
