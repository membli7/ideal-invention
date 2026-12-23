# Progress

## 2026-12-23 · Cloud workflow
The owner authorized automatic progression after verification. Keep separate authorization
for production, costs, destructive operations and external data sharing. Keep all audits.
The initial two files were verified on main at ab93e9f. No prior progress log existed.

Before this change, make check had no target. The workflow test failed on the manual gate.
Workflow make check passed in a clean staged copy. It covers documentation only. No app, database or CI exists yet.
Next step is T0 design and threat mapping.

## T0 · Design review

- [Threat register](threat-model.md) maps 14 risks to controls and future tests.
- [Architecture](decisions/architecture.md), [auth](decisions/auth.md),
  [sync](decisions/sync.md) and [accounting](decisions/accounting.md) define the defaults.
- [Model](data-model.md), [API outline](api.md) and [open decisions](questions.md)
  cover data, access and dependencies.
- The initial document test failed on missing threat-model.md. Reviewed actor coverage,
  public routes, role restrictions, atomic retry behavior and accounting examples.
  No app code exists. These are design checks only. No runtime audit, visual Mermaid
  rendering or human review claimed.
- Gate 0 passed design review. make check passed in a clean staged copy and
  git diff --cached --check passed. Next is T1. Expand the documentation check
  to the full toolchain before completing T1. Do not mark missing scanners as passed.

## T1 · Server checkpoint (in progress)

Acceptance for this step is a public read-only liveness route, secure production defaults,
locked server packages and a deployment check that treats warnings as failures.
The health test initially failed with missing config.settings. Ruff caught import order,
which was corrected. make check passed from a clean staged copy with the documentation
checks, Ruff and six pytest tests including manage.py check --deploy --fail-level WARNING.
Only /health exists. The response is constant and requires no database. Do not run initial
auth migrations until the T2 custom user is configured. Production HSTS requires HTTPS
on the entire chosen domain and its subdomains before any deployment.

Python 3.12, uv and libpq were available. Checked direct release metadata from PyPI.
Django and DRF use BSD-3-Clause, pytest and Ruff use MIT, Psycopg uses LGPL-3.0-only
and the system libpq. These are server dependencies, not bundled client libraries.
Development checks generate ephemeral test settings. No production credentials used.

Remaining T1 work includes Flutter, Compose, Celery, full Make targets, CI, type checks,
security tools and a disposable secret detection test. No database connectivity,
migration, device test or security audit is claimed. The cloud CLI plugin catalog timed
out and no Daybreak plugin was exposed. Applied the published Codex Security threat
model guidance manually and retry plugin discovery at future audit checkpoints.
