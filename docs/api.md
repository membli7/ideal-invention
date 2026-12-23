# Proposed internal API

These are project design paths, not provider specifications or implemented routes.
Anonymous access is limited to GET /health, POST /auth/otp/request and POST /auth/otp/verify.
All other operations require credentials. Prefix shop resources with /shops/{shop_id}/.
Reject unknown fields and out-of-scope IDs. Scope lists, previews, media and jobs too.

| Resource and method | Owner | Attendant |
|---|---|---|
| GET /shops and own devices, POST /auth/refresh, logout or own device revocation | Own only | Own only |
| POST /shops, GET/POST memberships, GET audit | Manage owned shops | Denied |
| GET products, GET stock | Includes cost | Active products, price and quantities only |
| POST products, archive, import preview/confirm, suppliers, purchases, counts, adjustments | Allowed | Denied |
| POST receipts-of-stock | Receive or value | Quantity and product only against assigned receipt, no cost response |
| POST sales and GET own receipts | Shop-wide | Sell at server price and view own scoped receipts |
| POST returns, reversals, adjustments to prices or discounts | Allowed | Denied |
| GET/POST customers, debts and repayments | Allowed | Denied pending scoped credit workflow |
| GET/POST expenses, owner funds, cash close, transfers, opening balances | Allowed | Denied |
| POST mpesa preview, confirm, match and agent log | Allowed | Denied |
| POST receipt images, draft confirmation, GET draft | Allowed | Denied |
| GET reports, exports and ledger | Allowed | Denied |
| POST sync and GET scoped changes | Per operation | Same restrictions as online |

All writes carry a UUID idempotency key. Bind it to identity, scope and validated content.
Return the canonical object ID, status, version and per-item reason codes where relevant.
Never trust client totals or caller-supplied ownership. List reads use opaque scoped cursors.
Reject invalid input with 400, missing credentials with 401, denied role with 403, invisible
object with 404, conflicting reuse with 409 and throttling with 429. Return localized
client messages by code. No sensitive values in errors. The T3 permission matrix must
enumerate each concrete route and method including deliberate public exceptions. Cover
success, anonymous, foreign shop, invalid role and bad input with documented exceptions.
