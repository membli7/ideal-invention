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

## T1 · Secret detection checkpoint

The initial make check-secrets failed because the target was absent. Installed the
MIT-licensed Gitleaks 8.30.1 release in a disposable tools directory after checking the
Linux x64 archive SHA-256 against GitHub release metadata. Install the same version
on PATH before running make check. The [release](https://github.com/gitleaks/gitleaks/releases/tag/v8.30.1)
provides the binaries. This step scans the current tree. CI should also check history.

make check-secrets detected one synthetic value outside the repository, removed its
temporary directory and reported zero leaks in the staged source. Clean-copy make check
also passed with six server tests. OpenAI's Codex Security threat model projection
processed all 14 rows. This is document processing, not a completed Daybreak scan.

Flutter 3.50.4 archive checksum matched the official stable release. Automatic review
blocked startup due to cloud metadata access. Do not retry that network action.
Use an isolated runner without metadata access for client checks. No verified client
files yet. Continue T1 with the remaining tooling and CI. Do not start T1-AUDIT yet.

## 2026-12-23 · T1 server analysis and deployment checks

Started from cea5be6. Acceptance for this step requires strict typing and security scans
on server Python, a separate production settings CLI check and a regression test for
insecure settings. No database or production credentials are needed.

- Before implementation, make check-types and make check-bandit had no targets.
  Strict mypy reported six untyped tests. Bandit identified two low-severity subprocess
  warnings in the deployment test. The new isolated regression test initially failed
  because Django settings were unavailable.
- Moved test initialization to conftest, added return types and used Django's command API
  for deployment tests. The negative test verifies W008 when HTTPS redirection is absent.
  The CLI still runs separately with ephemeral values and warnings treated as failures.
- make check-types check-bandit check-deploy test passed. Strict mypy covered seven files,
  Bandit reported no issues or skipped files, the deployment CLI passed and seven tests
  passed. Ruff initially flagged nested contexts. After combining them, make check passed in a clean staged copy.
- Verified PyPI releases for mypy 2.5.0 and django-stubs 6.1.3 (MIT), Bandit 1.9.4
  (Apache-2.0). All are locked development tools. No scanner rules suppressed.
- Daybreak connected but reported no available scan credits and no saved repository scans.
  No paid scan launched. Client and database integration remain unverified.
  Next T1 step is read-only CI for make check with immutable action references.

## T1 · Read-only GitHub Actions

Acceptance is a push and pull request workflow on the standard public Linux runner with
contents read permission, no persisted credentials, immutable action references and
a mandatory make check. The local workflow contract test first failed on the missing
workflow. It passed after implementation, as did actionlint 1.7.12. Verified the
actions/checkout v7.0.1 MIT release commit and pinned its full SHA. The installation
step checked Gitleaks and uv archives against published SHA-256 digests. No cache,
write token, production secrets or external code analysis service is used.

Executed the tool installation step and make check using uv 0.14.0 in a clean copy.
Seven tests passed. Gitleaks git mode passed against a disposable single-commit tree.
A direct clone failed certificate validation, so the full history scan and hosted run
still need confirmation via GitHub Actions. Next inspect the workflow result for this
commit, then continue T1 scanners and isolated client verification.

## T1 · Hosted CI verified and local Semgrep rules

GitHub reported [run 51403050247](https://github.com/membli7/ideal-invention/actions/runs/51403050247)
successful on main for e250575. This confirms the read-only workflow, history scan
and then-current make check. Verify each new revision separately.

This step requires local rule fixtures to distinguish safe and unsafe code, cover
all server Python including tests and block findings. make check-semgrep was initially
absent. The first incomplete ruleset failed with missing annotated rule IDs. The
initial directory scan skipped tests by default, so the project ignore file limits
exclusions to installed environments. A clean non-Git copy still skipped tests, so
the Makefile explicitly supplies every server Python file outside the environment.

- Verified Semgrep 1.190.0 (LGPL-2.1-or-later) on PyPI. Use Python 3.12 on Linux x64.
  Refresh the isolated scanner lock after dependency review using
  uv pip compile --python-version 3.12 --no-annotate --no-header --generate-hashes
  tools/semgrep/requirements.in -o tools/semgrep/requirements.txt.
  Installation requires hashed wheels. No remote rules or metrics.
- make check-semgrep passed all three fixture groups. The scan covered seven server
  files and reported zero findings for debug mode, CSRF exemptions and constructed SQL.
  These narrow checks do not replace a full audit. Clean-copy make check passed.
- Next check this commit's hosted run. Continue T1 with offline dependency checks
  for pip-audit and OSV-Scanner, Compose, Celery and isolated Flutter verification.
  No client, migration or runtime database checks claimed. T1-AUDIT remains pending.

## 2026-12-24 · T1 scanner dependency remediation

[Hosted run 51403926337](https://github.com/membli7/ideal-invention/actions/runs/51403926337)
passed for ab8d702. Local index matched that tree. Two untracked Flutter drafts are
still unverified. Daybreak reported exhausted credits and no scan was launched.

Acceptance is to eliminate affected build dependencies while preserving all three
Semgrep rules, their fixtures, the seven server targets and blocking exit behavior.
OSV-Scanner 2.8.1 scan source --offline on server/uv.lock and the Semgrep lock
first returned 1. It reported five advisories for mcp 1.29.0 and two for wcmatch
8.5.2 in the Python scanner environment. No advisory matched the 28 server lock
entries. The Python frontend pins incompatible versions of these two libraries.

The Linux x64 lock now pins just the official Semgrep 1.190.0 wheel by SHA-256.
Only its standalone native executable runs. The --experimental flag selects this
CLI implementation. Do not use the Python entry point or an old scanner virtualenv.
Existing local virtualenvs are not removed. No rule exclusions were introduced.
To refresh, verify the manylinux x86_64 wheel digest from PyPI, update the two pins
and rerun the rule tests and the direct negative scan.

make check-semgrep passed 3/3 rule tests and scanned all seven files. Running the
same scanner with --error on the fixture found four violations and exited 1.
Offline OSV retest returned 0 for the server and scanner locks. This checks package
advisories, not bundled native libraries. Clean staged make check passed. Next add
the offline OSV scan to make check, including failure on a missing advisory database.

## T1 · Offline dependency verification

[Hosted run 51461112228](https://github.com/membli7/ideal-invention/actions/runs/51461112228)
passed on dda2d22, including native Semgrep. The next acceptance check requires every
locked PyPI distribution to appear in OSV results and advisories or missing data to
stop the build. The scanner must never transmit the dependency inventory.

make check-osv initially had no target. An absent database returned 127, and a
temporary requirements file naming an affected version returned 1 without installing
it. The inventory tests failed on the absent module. After implementation, both
tests passed, including rejection of omissions, wrong versions and wrong ecosystems.
make check-osv verified detection, all 28 server entries and the Semgrep wheel with
zero matched advisories. Ruff passed on the inventory scripts. Clean-copy make check
passed. This does not cover OS packages, native libraries or the unverified client.

The [Apache-2.0 OSV-Scanner release](https://github.com/google/osv-scanner/releases/tag/v2.8.1)
is pinned by checksum. Each run downloads the official complete PyPI advisory archive
and uses [offline matching](https://google.github.io/osv-scanner/usage/offline-mode/).
The downloads themselves require internet access. Next verify hosted CI for this
commit and continue T1 with local pip-audit integration and the development stack.

## T1 · Installed Python package audit

[Hosted run 51461603423](https://github.com/membli7/ideal-invention/actions/runs/51461603423)
passed on bf109fa. Acceptance for this step is to audit installed packages in each
environment against its own lock, reject unresolved versions or missing evidence
and keep inventory local. The initial make check-pip-audit target was absent.
Tests first failed on the missing module, then on the missing per-lock scope.

- Use the Apache-2.0 [pip-audit 2.10.1](https://pypi.org/project/pip-audit/2.10.1/)
  Python Auditor and PipSource APIs with a local vulnerability service. This checks
  installed versions against the same OSV snapshot as the lockfile scan. It does
  not provide a second advisory source. The default CLI would query an external
  service. Internal Python APIs may change, so retest before upgrading. Use
  uv pip compile --python-version 3.12 --no-annotate --no-header --generate-hashes
  tools/pip-audit/requirements.in -o tools/pip-audit/requirements.txt after review.
- make check-dependencies passed five adapter tests, two inventory tests, the known
  advisory probe and scans of 28 server, one native scanner and 29 audit lock entries.
  Installed counts on Linux were 26, one and 29 respectively. No matched advisories.
  Ruff and clean staged make check passed with seven server tests.
- Next confirm hosted CI. Then add non-root PostgreSQL and Redis Compose services,
  Celery and make run. This workspace has no Docker daemon. Verify Compose syntax
  locally and run integration checks on an isolated CI runner. Flutter verification
  still requires isolation from cloud metadata. T1-AUDIT has not started.

## T1 · PostgreSQL and Redis development services

[Hosted run 51462084743](https://github.com/membli7/ideal-invention/actions/runs/51462084743)
passed for fcab7db. This step requires pinned images, non-root processes, loopback
bindings, authenticated health checks and a separate unprivileged database login.

- docker-compose config failed on the missing configuration before implementation.
  Verified the official Docker Library tags and Docker Hub manifest digests for
  PostgreSQL 19.0 (PostgreSQL License) and Redis 8.12.2 (AGPLv3 option, separate
  unmodified server). See [local setup](local-development.md).
- With checksum-verified Compose 5.8.1, config rejected absent credentials. With
  ephemeral values, config --format json passed checks for exact services, non-root
  users, loopback bindings, health checks, digests, dropped capabilities and
  no-new-privileges. sh -n tools/check_services.sh and clean staged make check passed.
- No Docker daemon is available here. Verify the hosted services step for this
  commit before relying on startup, SQL initialization, role flags or Redis access.
  It runs on a disposable runner using generated credentials and no migrations.
  Next add Celery and make run, then finish isolated Flutter checks within T1.

## 2026-12-24 · T1 worker configuration

[Hosted run 51462723185](https://github.com/membli7/ideal-invention/actions/runs/51462723185)
passed on 3fae9df including PostgreSQL and Redis startup, non-root, role and
authentication checks. The local tree matched that revision with two untracked
client drafts. Daybreak reported no available scan credits.

Acceptance requires authenticated Redis, JSON-only task input, no persistent results
and a worker ping in isolated CI. The first worker test failed on missing config.celery.
Configured Django task discovery with Celery 5.7.0 (BSD-3-Clause), its Redis extra
(redis 8.2.1, MIT) and development celery-types 0.26.0 (Apache-2.0), checked on PyPI.
Worker and Django processes require REDIS_PASSWORD. Use generated values in tests.
No business tasks, user records or migrations added.

make test check-types check-bandit check-deploy passed ten tests, strict typing, Bandit
and deployment checks. Ruff formatting, lint, sh -n tools/check_services.sh and clean
staged make check passed. No local Docker runtime. Confirm the broker round trip in
hosted CI before the next T1 step, make run and isolated client checks.

## T1 · Local HTTPS API and worker startup

[Hosted run 51506024350](https://github.com/membli7/ideal-invention/actions/runs/51506024350)
passed on 6a82325 including a real Celery ping over authenticated Redis.
The next acceptance check is one local startup command for the data services,
worker and API without relaxing HTTPS settings or running migrations.

make -n run initially reported no target and the ASGI tests failed on the missing
entry point. Added the Django ASGI entry point and Uvicorn 0.58.0 (PyPI, BSD-3-Clause)
as a locked development dependency. The launcher binds to loopback, generates a
one-day certificate, checks /health with certificate verification and stops both
children on exit. It removes the temporary key and does not start the Flutter client.

make -n run, shell syntax checks, two ASGI tests and clean staged make check passed.
Direct launcher testing confirmed the HTTPS health response and signal shutdown.
Local Redis was unavailable as expected without Docker. Verify the hosted combined
launcher and worker smoke test next. Then finish offline Flutter validation within T1.

## T1 · Isolated Flutter foundation

[Hosted run 51506491907](https://github.com/membli7/ideal-invention/actions/runs/51506491907)
passed for e953ffc including verified local TLS health and a live worker response.
This step requires a shared Android/web entry point, reproducible locked SDK packages,
formatting, analysis and two narrow-screen widget tests with no external network access.

- Checked the Flutter stable release index, SDK SHA-256 and pub.dev for the official
  material_ui 1.14.0 release (BSD-style Flutter license). Its archive hash matched
  the SDK preload cache. Gradle 9.5.0 has a distribution checksum. Android uses a
  provisional development ID, disables cleartext and backup, and has no release key.
- In a fresh isolated network namespace with only loopback, the initial pub resolution
  failed without preloading. Loaded the bundled packages and resolved Flutter tools
  offline, then the widget test failed on absent main.dart. The analyzer caught
  deprecated Material imports. Migrated to material_ui and regenerated translations.
- dart format, flutter analyze, flutter test and flutter build web with local resources
  passed. Both 320x568 language tests passed. Clean staged make check passed with
  a loopback-only client sandbox. The SDK cache is separate from the staged files.
  The Swahili title needs fluent review. No Android compilation, device test or
  application features claimed. Confirm the hosted Docker isolation step next,
  then assess T1 completion against the checklist before T1-AUDIT.

## 2026-12-24 · T1 completion and T1-AUDIT

Verified remote a740d23 and all 31 changed files. [Run 51507484795](https://github.com/membli7/ideal-invention/actions/runs/51507484795)
passed the full build and service checks. Standalone make setup test initially
lacked Dart on PATH. Rerunning with CLIENT_SANDBOX pointing to a loopback-only
wrapper passed 12 server and two Flutter tests. Flutter test --coverage reported
19/20 lines in main.dart. A temporary Python trace run including test threads
measured 66/67 executable lines in server/config before the audit.

Acceptance for [audit 01](audits/01.md) is evidence for settings, CORS, headers,
secrets, non-root containers, CI permissions and dependencies. All findings have
retests or follow-up tasks. No open Critical or High was found within that scope.

- pytest -q reproduced seven failures across missing CSP and blank credential cases.
  After fixes, 18 tests and two subtests passed. Python trace measured 77/78 lines
  in server/config. No business model or migration changes.
- python -m unittest discover -s tools/osv failed on both new Pub cases before
  the change. All four passed in the locked server environment after the fix.
  Reused the installed PyYAML 6.0.5 safe loader, verified against PyPI (MIT).
  sh tools/osv/check.sh passed for 29 Pub entries, 46 server entries and
  30 scanner entries. pip-audit passed for all three Python environments.
- Reviewed the staged diff. git diff --cached --check and clean staged make check
  passed with CLIENT_SANDBOX using a verified Flutter SDK, an empty network
  namespace with only loopback enabled, and the bundled offline package cache.
  Daybreak remained unavailable on retry. No paid scan, Android build, human
  language review or release verification was performed.
- Verify the hosted audit run on main. Once green, start T2 with failing tests
  for phone normalization and uniqueness, then create the custom user and test
  its initial migration against an empty isolated PostgreSQL database.

## T2 · Phone identity checkpoint

[Audit CI 51508715104](https://github.com/membli7/ideal-invention/actions/runs/51508715104)
passed on 9b89229. Acceptance for this step is a UUID user with a unique normalized
mobile number, one lookup key across equivalent input, a non-disclosing display,
and an initial migration tested with PostgreSQL. See [input policy](decisions/auth.md).

- python -m pytest -q tests/test_identity.py initially failed on missing accounts.models.
  Four additional separator cases failed before tightening the parser. Deferred field
  annotations fixed a Django runtime import error. pytest -q then passed 40 tests
  and two subtests. Ruff and mypy --strict passed after fixing field types and
  using immutable migration sequences.
  The first full check flagged nine plain test assertions (Bandit B101). Replaced
  them with SimpleTestCase checks, preserving all cases. pytest then passed 22 tests
  and 23 subtests. Bandit passed unchanged. Python trace across pytest and the three
  database tests hit 45/45 executable lines in accounts/models.py and phone.py.
- Docker was absent locally. Verified the signed Debian index and SHA-256 hashes
  for PostgreSQL 17.12 server and client packages, extracted to temporary storage.
  The sandbox rejected a Unix socket. Retried on loopback only with SCRAM and
  disposable credentials. manage.py makemigrations --check --dry-run reported no
  drift. manage.py test accounts --verbosity 2 applied accounts.0001_initial and
  passed three database tests on a fresh test database. No prior application
  schema exists. The separate CI test role can create test databases on ephemeral
  runners only. The application role and its permissions are unchanged.
- Reviewed the diff. sh -n tools/check_services.sh, git diff --cached --check and
  clean staged make check passed with the isolated Flutter wrapper. No OTP delivery,
  login session, client PIN, production credentials or shop permissions involved.
- Verify the hosted PostgreSQL 19 migration and tests on this commit before starting
  T2 challenge tests for expiry, reuse, attempt limits and phone/IP rate limits.
  Use a memory-only SMS fake and never log challenge data.

## T2 · Login challenge service

Verified [run 51510303450](https://github.com/membli7/ideal-invention/actions/runs/51510303450)
on de20f3e including the three PostgreSQL 19 tests. The local index matched the
remote tree. Acceptance here covers hashed, expiring, single-use codes with an
in-memory provider, uniform requests and shared phone and IP limits. See the
[login policy](decisions/auth.md). The HTTP and session work is still pending.

- manage.py test accounts.test_otp first failed on missing LoginChallenge.
  The migration check required django.contrib.postgres for array fields. Added
  that built-in app. Additional tests exposed acceptance of invalid operation
  IDs and extra budget rows on replay. Fixed both before rerunning.
- manage.py test accounts passed 20 PostgreSQL tests on a fresh local cluster,
  including races on send and verify, retries, expiry, failure on delivery,
  disabled users and limits across resends. A separate MigrationExecutor run
  upgraded 0001 with a synthetic account to 0002 and retained its UUID and phone.
  manage.py makemigrations --check --dry-run reported no drift.
- pytest -q passed 22 tests and 23 subtests. Python trace hit 113/113 executable
  lines in otp.py and 14/14 in sms.py. Ruff, strict mypy and Bandit passed.
  Reviewed lock ordering and the staged diff. git diff --cached --check and clean
  staged make check passed with isolated Flutter. Daybreak reported exhausted
  credits. No outbound message, paid service or production credential used.
- Verify hosted PostgreSQL 19 results on this commit. Next test the two documented
  OTP HTTP routes for uniform replies, strict input, browser CSRF and session
  rotation. Keep the public provider disabled outside explicit development tests.

## T2 · Browser login and logout

[Hosted run 51512301963](https://github.com/membli7/ideal-invention/actions/runs/51512301963)
passed for 9a7febb. Acceptance here covers the OTP request and verification
routes, strict JSON, non-disclosing replies, browser CSRF, session rotation and
logout limited to the calling session. Added GET /auth/csrf to the threat model
and API because the static Flutter page cannot seed Django's CSRF cookie.

- manage.py test accounts.test_web first caught a test-only typing import at
  runtime. After fixing it, seven tests failed with 404 before implementation.
  A new test then reproduced unbounded retention in the development SMS fake.
  Bounded it to 100 in-memory messages. Corrected the forwarding header test
  to use HTTP_X_FORWARDED_FOR and reran it against the direct-peer limit.
- manage.py test accounts passed 31 PostgreSQL tests including the browser
  client with real CSRF enforcement. pytest -q passed 22 tests and 23 subtests.
  Python trace hit 98/98 executable lines in accounts/web.py. Ruff, strict mypy
  and Bandit passed. Reviewed the staged diff and the anonymous allowlist.
  The first clean run exhausted temporary storage during Semgrep installation.
  Removed generated build caches from earlier disposable checkouts and reran.
  git diff --cached --check and clean staged make check passed with offline
  Flutter. No schema change in this step.
- The adapter is off by default. No real SMS, browser UI, device, production
  environment or Android credentials tested. No shop data exists on these
  routes. T3 must include them in the permission matrix. Confirm the hosted
  PostgreSQL 19 run, then write failing T2 tests for listing and revoking
  only one's own devices and denying revoked sessions on subsequent requests.

## T2 · Browser device revocation

Verified [run 51513674073](https://github.com/membli7/ideal-invention/actions/runs/51513674073)
and matching main tree at a5ba3c0. This step requires a device per browser login,
account-scoped listing and revocation, session denial after revocation or expiry,
and preservation of the prior schema's records during upgrade.

- New manage.py test cases first failed with 404 on the missing device endpoints.
  The added self-revocation case exposed a cookie that remained until the next
  request. Fixed it to clear immediately. The full accounts suite passed
  38 tests on verified PostgreSQL 17.12, including account ownership, malformed
  session binding, repeated revocation, CSRF and denial of expired devices via ASGI.
- manage.py makemigrations --check --dry-run found no drift. The empty test database
  applied 0003, and a separate disposable 0002-to-0003 upgrade preserved an existing
  synthetic account. Older browser sessions require fresh login. The browser
  lifetime is 24 hours and each successful login has a separate device record.
- pytest -q passed 22 tests and 23 subtests. Ruff, strict mypy and Bandit passed.
  Reviewed the staged diff and account ownership checks. git diff --cached --check
  and clean staged make check passed with Flutter isolated from external networks.
  Daybreak still reported exhausted credits. Android sign-in and the app PIN
  remain unverified and incomplete.
- Confirm the hosted PostgreSQL 19 checks. Next, write tests for Android bearer
  token expiry, refresh rotation, replay and device revocation. Keep credentials
  and the app PIN in platform secure storage when the client is connected.

## T2 · Android access and refresh token service

[Hosted run 51552560728](https://github.com/membli7/ideal-invention/actions/runs/51552560728)
passed for eefbfb4, including 0003 and 38 PostgreSQL 19 tests. Acceptance here
covers short-lived access, single-use refresh rotation, replay revocation,
shared account device revocation and storage of credential digests only.
See [Android token policy](decisions/auth.md).

- manage.py test accounts.test_android_tokens first failed on the missing service.
  Implemented opaque pairs with Python secrets and Django keyed digests. A
  PostgreSQL device lock serializes refreshes and a partial unique constraint
  allows one current grant. Access expires after five minutes and devices after
  30 days. A retired refresh invalidates the device. Browser revocation also
  blocks Android access and refresh for that account's selected device.
- manage.py makemigrations --check --dry-run found no changes. The PostgreSQL
  accounts suite passed 48 tests on a clean schema. Tests cover simultaneous refresh,
  failure during rotation, expired or revoked devices, a disabled account and
  browser-to-Android revocation. A separate upgrade from 0003 preserved the prior
  account and left the new grant table empty.
- pytest -q passed 22 tests and 23 subtests. Ruff, strict mypy and Bandit passed.
  Reviewed the staged diff. git diff --cached --check and clean staged make check
  passed. Daybreak reported exhausted credits during this run.
- Confirm hosted migration and tests. Next write endpoint tests for Android
  OTP exchange, refresh throttling, bearer-only access and logout. Keep browser
  CSRF protection. Platform secure storage and local PIN remain subsequent T2 work.

## T2 · Android authentication API

[Hosted run 51553915436](https://github.com/membli7/ideal-invention/actions/runs/51553915436)
passed for 15f1522, including 0004 and all 48 PostgreSQL 19 tests. Local trace
covered all 82 executable lines in android_tokens.py at that checkpoint.

Acceptance for this step is a shared OTP flow with a bearer-only Android
exchange, refresh and logout. Native POSTs also use Django CSRF protection.
The refresh limit is a separate per-peer budget of 20 submissions per 15 minutes.
See [the API contract](api.md) and [the anonymous allowlist](threat-model.md).

- manage.py test accounts.test_android_web initially failed five tests because
  the native routes returned 404. The new routes share OTP proof handling and
  strict JSON parsing with the browser. Refresh and logout require the appropriate
  bearer type and use no-store responses. No browser session is created.
- manage.py test accounts passed 56 PostgreSQL tests. The new cases cover native
  CSRF, the shared single-use OTP, refresh replay, the direct-peer quota and its
  recovery, and logout isolation across two accounts. The migration drift check
  reported no changes. No schema change was needed for these routes.
- pytest -q passed 22 tests and 23 subtests. Ruff, strict mypy and Bandit passed.
  Reviewed the staged diff and route allowlist. git diff --cached --check and
  clean staged make check passed. Android client storage, local PIN and device
  testing remain unverified. No SMS was sent.
- Verify hosted CI. Next add Flutter Android integration tests for storing and
  clearing tokens via platform secure storage and for locking and unlocking
  the app locally. Verify the exact Android tooling and secure storage support
  before wiring the production adapter.

## T2 · Android secure storage adapter

Verified [hosted run 51555340050](https://github.com/membli7/ideal-invention/actions/runs/51555340050)
on 568f359. The direct Git clone failed TLS verification. Used the GitHub archive
for that exact commit and matched its prior tree d67afe5. Daybreak still reported
credits exhausted. No paid scan, production credential or external SMS used.

Acceptance for this step is one validated access and refresh pair in Android secure
storage, replacement and scoped deletion, no web fallback and safe failure on
corruption. Checked the official Flutter 3.50.4 archive and plugin Gradle sources
for API 24 compatibility. Verified the BSD-3-Clause flutter_secure_storage 11.2.0
release and seven extra platform dependencies against pub.dev archive digests.
The Flutter SDK supplies integration_test. See [storage policy](decisions/auth.md).

- Flutter tests initially failed on the missing android_vault.dart. The isolated
  flutter test --coverage --no-pub run then passed seven tests with 21/21 vault
  lines covered. Five use the plugin through a simulated platform channel.
  flutter analyze --no-pub passed. bash tools/fetch-pub.sh verified all eight
  extra archive hashes. The build still resolves packages offline.
- flutter test --no-pub integration_test/android_vault_test.dart -d android
  reported no Android device. The separate test needs a clean disposable Android
  installation. No Android build, Keystore round trip, restart durability or
  connection to the login flow is claimed.
- Reviewed the staged diff. Clean staged make check passed with loopback-only
  Flutter, including 22 server tests, 23 subtests, seven Flutter tests, web build,
  dependency coverage of 69 Pub entries and all required scans. After adding this
  log, recheck documentation, secrets and whitespace. No schema change.
- Confirm hosted CI, then implement the failing PIN lock tests, including restart,
  lockout, secure storage failure and interrupted unlock. Keep T2 open.

## T2 · Android local PIN service

Verified [run 51602597500](https://github.com/membli7/ideal-invention/actions/runs/51602597500)
on 21b95a5. The local PIN must survive app restarts, limit guesses, reject
concurrent attempts, deny access on storage failures and lock immediately on
logout or interruption. The [policy](decisions/auth.md) records the six-digit
choice, five-guess budget and limitations on compromised devices.

- flutter test --no-pub test/pin_lock_test.dart first failed on missing
  pin_lock.dart. A subsequent logout test and analyzer run failed on the
  missing endSession method. Added serialized local cleanup and tested a race
  with unlock. Verified pub.dev releases and hashes for BSD-3-Clause hashlib
  4.2.5 and its convertlib 4.4.4 dependency. Hashing and verification use
  library APIs in a worker isolate. No custom cryptographic primitive.
- flutter test --coverage --no-pub passed all 16 tests including failed writes,
  fresh salts, corrupt records and attempt exhaustion across new instances.
  Coverage hit 51/51 lines in pin_lock.dart and 25/25 in android_vault.dart.
  The tests use synthetic inputs and simulated storage. The Android integration
  suite now also checks local PIN enrollment and unlocking. No connected device,
  real restart, low-end performance, PIN UI or authenticated enrollment verified.
- Reviewed the staged diff and credential deletion order. Clean staged make check
  passed with isolated Flutter, web build, analyzer, 22 server tests and 23
  subtests, dependency scans covering 71 Pub entries, and the remaining scanners.
  Recheck documentation, whitespace and secrets with this log. No schema change.
- Confirm hosted CI. Next implement the bilingual Android enrollment and lock
  screen tests, prevent late unlock on backgrounding and gate startup on stored
  session presence. T2 still needs client login and device verification.

## T2 · Android PIN screen and startup guard

Acceptance is matching enrollment input, hidden digits, relocking on departure
from the foreground and no disclosure of stored sessions, even on a delayed
callback. Public screens still show only the project title or an error.

- flutter test --no-pub test/pin_gate_test.dart initially failed on the missing
  widget. Simulated the resumed lifecycle for widget tests in both languages.
  test/session_entry_test.dart failed because startup never checked the vault.
  Added a presence-only check and kept the web target outside Android storage.
- Two existing shell tests then timed out. Automatic approval review rejected
  updating main with the separate PIN service commit during those failures.
  Left main at 21b95a5. A dedicated stalled-channel case reproduced the missing
  error state. Bounded the read-only startup check to ten seconds. Kept all test
  assertions and scanner rules. Verify the combined service and UI together.
- flutter test --coverage --no-pub then passed 26 tests including both original
  shell tests and the new timeout regression. Coverage hit 94/95 lines in
  pin_gate.dart and all 77 lines across the service and vault. Checked the
  localized controls at 320 by 568. Swahili strings still need fluent review.
  No Android SDK, emulator, hardware or live login flow verified here.
- flutter build bundle --no-pub --debug --target-platform android-arm64 first
  failed on a missing Android SDK. Verified the Debian trixie index signatures
  with sqv and package SHA-256 digests. Extracted SDK components and platform
  tools into a temporary directory. adb version reported 34.0.5. Retried in
  a loopback-only network namespace with ANDROID_HOME set. Both lib/main.dart
  and integration_test/android_vault_test.dart compiled to non-empty Flutter
  kernel bundles. This does not exercise Gradle, Kotlin, the native plugin,
  an APK, or a real Android device. No signing or deployment performed.
- Reviewed the combined diff and repeated make check in a fresh staged tree.
  All 26 Flutter tests, the analyzer, web build, 22 server tests, 23 subtests,
  Gitleaks, Bandit, Semgrep, OSV, pip-audit, mypy, Ruff and deployment checks
  passed. No migrations or public endpoints changed. Recheck the progress log
  with the documentation, secrets and whitespace checks before pushing.
- Confirm this combined revision on hosted CI. Next write T2 tests for a
  same-origin Android HTTPS client using a fake transport for CSRF bootstrap,
  OTP request and verification, redirect denial and ambiguous refresh handling.
  Connect successful fresh login to PIN enrollment before storing the pair.
  The signed-out title is still a placeholder and enrollment is not yet reachable
  through sign-in. Retry native verification on an isolated Android runner.

## T2 · Android authentication transport

Verified [run 51604309874](https://github.com/membli7/ideal-invention/actions/runs/51604309874)
for b2f893e. The remote tree matched ea66802. The earlier transport draft was
absent after scratch cleanup. Rebuilt it from the API contract and recorded
tests. Acceptance includes HTTPS, CSRF, UUID retry handling, no redirects,
bounded replies, and denial of overlapping or ambiguous refresh attempts.

- flutter test --no-pub test/android_auth_api_test.dart failed on the missing
  adapter and package. Verified pub.dev metadata, licenses and SHA-256 values
  for http 1.7.0 (BSD) and uuid 4.7.0 (MIT). The SDK supplies the other locked
  dependencies. After implementation, flutter test --coverage --no-pub
  test/android_auth_api_test.dart passed 11 cases with 84/84 adapter lines hit.
- In a disposable loopback-only checkout, ran the locked Django ASGI service
  over HTTPS with a temporary certificate and SMS disabled. The first health
  probe raced startup, then succeeded on retry. flutter test --no-pub
  test/local_peer_test.dart passed using a trust context restricted to that
  certificate. The actual client obtained CSRF and reached the disabled SMS
  response (503). Issuance, rotation and logout still used simulated replies.
  This extra local probe is outside the committed suite. No real messages sent.
- Daybreak reported credits exhausted. No paid scan attempted. Reviewed the
  diff, CSRF cookie policy, request paths and refresh handling. No new server
  endpoints or schema changes. Android hardware and end-to-end login unverified.
- Clean staged make check passed with 37 Flutter tests, web build, analyzer,
  22 server tests and 23 subtests, Ruff, mypy, deployment checks and security
  scans. OSV covered 76 Pub entries. Recheck docs, whitespace and Gitleaks
  after this log update.
- Verify hosted CI. Next finish the T2 Android session controller tests using
  simulated secure storage and the real PIN service. Require proof before
  PIN enrollment, persist both tokens only after confirmation, fail closed
  on partial storage and serialize refresh with logout. Wire the client UI
  after the controller checks pass.

### T2 · Android session lifecycle · 2026-12-24

- Verified main at cd6ae04. Require OTP proof and a confirmed PIN before
  persistence, a readable token pair before unlock and one writer through
  refresh and logout. Keep incomplete grants out of storage.
- In a disposable loopback-only checkout, flutter test --no-pub
  test/android_session_test.dart failed first on the missing controller.
  A later regression case observed an open session while the pair was still
  being read. Added a readiness check. Repeated with --coverage and all 11
  passed, covering 76/76 controller lines. flutter analyze passed.
- Reviewed the diff for stale proofs, reuse of consumed grants, interrupted
  writes and local versus remote logout. HTTP and platform storage simulated,
  real PIN service used. No new dependencies, endpoints or migrations.
- Clean staged make check passed with 48 Flutter tests, analyzer, web build,
  22 server tests plus 23 subtests, deployment checks, static checks and
  security scanners. Recheck docs, whitespace and Gitleaks after logging.
- Device durability, real SMS and hosted checks on this change remain open.
  Daybreak still unavailable due to exhausted credits. Next wire the Android
  phone and code forms to enrollment and sign-out in English and Swahili.
  Keep a missing service origin offline and reject insecure configuration.

## T2 · Android sign-in screens

- Hosted checks passed on cd6ae04 (run 51650345176) and 995e826 (run
  51650827849). Require a trusted HTTPS build origin, localized sign-in,
  confirmed PIN enrollment, immediate relock and distinct sign-out results.
- In an isolated checkout flutter test --no-pub test/android_login_test.dart
  first failed on missing Android configuration. Five tests passed, then a
  fast pause and resume without a frame left code input intact. Changed to
  clear on the lifecycle event. flutter test --coverage --no-pub on the same
  file passed all nine tests. Coverage reached 84/87 lines in android_login
  and 92/95 in phone_form. flutter analyze --no-pub passed. Simulated HTTPS
  and platform storage in these tests, with the actual PIN service. Checked
  both locales at 320 by 568. Swahili needs fluent review.
- Reviewed the diff for origin selection, retries, interruption, failure
  messages, the Internet permission and sign-out cleanup. No SMS permissions,
  new dependencies, server endpoints or schema changes. Sign-in is disabled
  without SHOP_API_ORIGIN. Keep different environments in separate installs.
- flutter build bundle initially lacked an SDK. Checked Debian trixie index
  signatures with sqv and package SHA-256 digests, extracted temporary tools
  and verified adb 34.0.5. In a loopback-only namespace, flutter build bundle
  --no-pub --debug --target-platform android-arm64 produced nonempty kernels
  for the app with a reserved HTTPS test origin and for the integration test.
  flutter test --no-pub integration_test/android_vault_test.dart -d android
  found no Android device. No APK, native plugin or device durability proven.
- Additional disposable checks used signed-index Debian PostgreSQL 17.12
  alongside the separate hosted PostgreSQL 19 check. A local socket was
  unavailable. Retried on isolated loopback with temporary credentials,
  including the required Redis setting omitted on the first TCP attempt.
  manage.py migrate --noinput and manage.py test accounts passed all 56
  tests. Started Django with a temporary HTTPS certificate. Health succeeded
  on retry. flutter test --no-pub test/full_peer_test.dart passed in a
  disposable checkout using the matching transport. It requested a code
  through the memory adapter, verified it, rotated credentials, logged out
  and confirmed 401 on subsequent refresh. The local harness is outside
  the committed tests. No real phone or external provider involved.
- Clean staged make check passed. 57 Flutter tests, web build, 22 server
  tests and 23 subtests, deployment checks, Gitleaks, Bandit, Semgrep, OSV,
  pip-audit, mypy, Ruff and Flutter analyzer passed. A separate JSON and XML
  check confirmed 25 matching locale keys, review markers, cleartext disabled
  and only Internet permission in the main manifest. Recheck documentation,
  whitespace and secrets after logging. Daybreak credits still exhausted.
- Confirm hosted CI. Keep T2 open. Retry the native vault test on a clean
  disposable Android installation. Independently write failing browser client
  tests for same-origin HTTPS, Django CSRF rotation, cookie-only login and
  logout, then implement the browser transport. Browser device management and
  real device verification remain outstanding. No external SMS or deployment.

## T2 · Browser authentication transport

- Hosted run 51651920668 passed on 96aa7e1. Require browser-managed
  cookies, current CSRF on every POST, HTTPS on the page origin and rejection
  of redirects, ambiguous cookies and nonempty success bodies. Reviewed
  Django's CSRF guide, the pinned HTTP client source and BrowserClient docs.
- flutter test --no-pub test/browser_auth_api_test.dart failed on the missing
  client. After implementation a denied storage read exposed a script error.
  Map cookie read failures to AuthFailure. The stalled request test also hit
  a Flutter guard conflict. Moved its request assertions after the clock step.
  flutter test --coverage --no-pub on both transport suites passed 18 tests,
  covering 51/57 browser transport lines, 10/10 shared challenge lines and
  74/74 Android transport lines. Reviewed the diff and request fields.
- A disposable entry point exercised the web-only imports. flutter build web
  --no-pub -t lib/transport_probe.dart passed. Node lacked browser startup
  APIs for Flutter's UI runtime. Compiled the same entry point using dart
  compile js with the Flutter web libraries spec. A local Node simulation
  with a mock document and fetch passed all three bootstrap and POST pairs,
  checking redirects, same-origin credentials and changing CSRF values.
  No browser or network service involved in that simulation.
- Clean staged make check passed with 64 Flutter tests, web build, analyzer,
  22 server tests plus 23 subtests, deployment checks, static checks and
  security scanners. No endpoint, dependency or migration added. Recheck
  docs, Gitleaks and whitespace after logging. Daybreak credits exhausted.
- Confirm hosted CI. Next test browser session recovery through GET
  /auth/devices, including 401, malformed lists, self-revocation and lost
  login replies. Wire sign-in, sign-out and device management to the web
  shell and verify against isolated Django in a browser. Native Keystore
  and Swahili review still unverified. Stay in T2.

## 2026-12-26 · T2 verification blocker

- Main remained at e0fd0af, hosted run 51652718187 passed. A local T2
  device change passed make check but the post-log make check-secrets
  missed its planted random sample. Held the change and reproduced against
  the unchanged scanner in a separate clean tree.
- A disposable probe against Gitleaks 8.30.1 missed 6 of 512 token_hex(24)
  samples. A fixed low-entropy random source also failed the original test.
  The pinned generic-api-key rule uses a 3.5 entropy threshold and stopwords
  including hexadecimal strings. The exact original sample was not retained.
- Generate a deterministic synthetic 48-character value in the temporary
  directory at runtime. Keep the required detection exit code, cleanup,
  repository scan, history scan and scanner rules unchanged. The low-entropy
  source regression passed. Twelve further python tools/check_secrets.py
  runs each detected and removed the fixture and found no source leaks.
- Reviewed the diff. Ruff format and lint on the script passed. Clean staged
  make check passed with 64 Flutter tests, web build, analyzer, 22 server
  tests plus 23 subtests, deployment checks and all configured scanners.
  Recheck documentation, whitespace and secrets. Daybreak still reports
  exhausted credits. Confirm hosted CI and reapply the pending T2 device
  change on this exact tree, then rerun the full suite.

## 2026-12-26 · T2 browser device discovery and revocation

- Started from e0fd0af. Matched the 871fcb1 tree and verified hosted run
  51652718187. Acceptance covers session recovery without replay, strict
  device parsing, self-revocation and no access on malformed or stale data.
- flutter test --no-pub test/browser_devices_test.dart failed on the missing
  API. Checked Django's pinned JSON encoder and Dart date normalization.
  After implementation flutter test --coverage --no-pub on browser_devices
  and browser_auth_api passed all 12 tests. Hit 23/23 device parser and
  64/70 browser API lines. flutter analyze --no-pub passed.
- In a disposable loopback-only namespace, manage.py migrate --noinput and
  manage.py test accounts passed on PostgreSQL 17.12 with 56 tests. Verified
  temporary tools against the signed Debian trixie package index. The stock
  Chromium launcher was missing its binary and the full build required a
  blocked local socket. The sandboxed headless shell ran successfully.
- Compiled a disposable Dart browser probe with dart compile js using the
  Flutter web libraries. Ran against Django ASGI over HTTPS with a temporary
  certificate trusted only by a disposable profile. Seven checks passed
  including signed-out state, memory-only OTP, reading the current device,
  session reuse by a fresh client, self-revocation, fresh login and logout.
  A second isolated test ran two separate Chromium profiles. One revoked
  the other and kept its own session. The revoked profile's next device
  lookup was signed out. Both disposable probes used real browser cookies.
  This tested the transport, not the Flutter screens. No external SMS.
- Reviewed the diff, bounded replies, path construction and CSRF handling.
  Reapplied on the checked scanner fix and repeated make check.
  No new endpoint, dependency, permission or migration. Daybreak usage
  returned credits_exhausted. No paid scan launched. Android device checks
  were retried with flutter test --no-pub integration_test/android_vault_test.dart
  -d android and found no device.
- Clean staged make check passed with 69 Flutter tests, web build, analyzer,
  22 server tests and 23 subtests, Ruff, mypy, deployment checks, Bandit,
  Semgrep, Gitleaks, pip-audit and OSV. Recheck docs, whitespace and secrets
  after logging. Confirm hosted CI. Next write failing bilingual widget tests
  for browser startup, sign-in, session recovery, device controls and logout.

## 2026-12-26 · T2 browser sign-in and device screens

- Started from c221a0c after the scanner fix 9daac1f passed hosted run
  51876250544. Require startup and resume checks, phone login, handling of
  uncertain replies without replay, confirmation for other-device revocation,
  current browser logout and visible failure states in English and Swahili.
- flutter test --no-pub test/browser_login_test.dart failed on the missing
  browser entry. Seven cases passed after wiring. A subsequent case caught
  the lack of seconds for nearby sign-ins. Added seconds and reran with
  --coverage. All nine passed at 320 by 568. Hit 64/65 lines in browser_login
  and 62/62 in device_list. Checked all 36 locale keys match and Swahili
  entries are marked needs-review. Verified the 2026 Nairobi offset with
  zoneinfo. No fluent review claimed.
- Reviewed the diff for late replies, focus changes, stale account access,
  device selection, failure text and credential handling. No new dependency,
  server route or schema. API and storage are faked in the widget suite.
- In a separate checkout flutter build web --no-pub --no-web-resources-cdn
  -t integration_test/web_probe.dart compiled a temporary UI test. On first
  run it stopped at the phone form before a POST. Registered Flutter's test
  keyboard explicitly, checked the entered value and waited for layout.
  With no application changes, the sandboxed Chromium headless shell passed
  all six UI checkpoints twice against isolated Django and PostgreSQL over
  loopback HTTPS. Verified 401 at startup, in-memory SMS delivery, verification,
  session recovery after remounting in Swahili, logout and 401 after remount.
  A test-only loopback harness supplied the code to the test. No real SMS
  or test route added to the project. Browser system and graphics diagnostics
  were present. This does not verify visual quality or a physical keyboard.
- flutter build bundle --debug --no-pub --target-platform android-arm64
  produced nonempty kernels for the app and Android integration test using
  temporary signed-index Debian SDK components. No APK or Keystore execution.
- Clean staged make check passed with 78 Flutter tests, web build, analyzer,
  22 server tests and 23 subtests, Ruff, mypy, deployment checks and security
  scanners. Recheck docs, whitespace and Gitleaks. Daybreak still unavailable.
- Confirm hosted CI. Keep T2 open for Android verification. Next retry
  flutter test --no-pub integration_test/android_vault_test.dart on an empty
  disposable Android installation and verify storage and relock on restart.
  If unavailable, extend the Android integration test to connect a simulated
  OTP exchange with real plugin persistence and cleanup. No T3 work yet.

## 2026-12-26 · T2 Android session integration scenario

- Verified main at c8d7af2, tree 7e55cb7 and hosted run 51877008059.
  Require OTP proof and PIN before storage, a locked replacement controller,
  rejection of a wrong PIN, token rotation and cleanup on logout or revocation.
  Refuse pre-existing records before registering any test cleanup.
- flutter test --no-pub integration_test/android_vault_test.dart -d android
  found no Android device with adb 34.0.5. No local KVM device. Followed
  the fallback in the prior log. The host test failed first on the missing
  shared scenario. flutter test --coverage --no-pub test/android_session_test.dart
  passed all 13 tests with 81/81 controller and 27/27 vault lines hit.
  Simulated the plugin channel on the host. The Android entry point leaves
  the plugin intact. Both use a simulated network. No SMS or external data.
- flutter build bundle --debug --no-pub --target-platform android-arm64
  -t integration_test/android_vault_test.dart produced a nonempty kernel.
  No APK, Keystore or process restart verified. The controller test covers
  recreation in one process only. Daybreak reported credits_exhausted.
- Reviewed the diff and guards against exposing or deleting existing data.
  Isolated PostgreSQL 17.12 migrate and manage.py test accounts passed
  56 tests. Clean staged make check passed with 80 Flutter tests, web build,
  analyzer, 22 server tests, 23 subtests, Ruff, mypy, deployment checks and
  all configured scanners. Recheck docs, whitespace and secrets after logging.
- Confirm hosted CI. A separate widget regression reproduced an uncaught
  VaultFailure when token persistence and rollback both failed. Next keep
  sign-in blocked, show the existing cleanup warning and verify a safe retry,
  including interruption during the write. Keep T2 open for device checks.

## 2026-12-26 · T2 recover interrupted Android enrollment cleanup

- Verified main at 7f40976 and hosted run 51908094522.
  If saving the token pair reports an error after
  writing, and deleting it also fails, never open the home screen. Offer the
  existing bilingual erase warning and retry even across an app switch.
- flutter test --no-pub test/android_login_test.dart --plain-name
  "incomplete enrollment" first reproduced an uncaught VaultFailure and
  disabled PIN field. Notify the active sign-in screen of rollback failure
  from the session, independently of the PIN widget. Retire the failed
  controller and use a fresh one to retry logout and removal.
- flutter test --coverage --no-pub on android_login and android_session
  passed all 24 tests including foreground and interrupted writes. Coverage
  hit 91/93 login and 84/84 controller lines. flutter analyze passed.
  Reviewed the diff for stale callbacks, logout retries and session isolation.
- In an additional disposable harness, ran flutter test --no-pub
  test/mobile_probe_test.dart and a Chromium browser with Django ASGI and
  PostgreSQL over isolated HTTPS. All seven browser checkpoints and the
  Flutter test passed. The host client unlocked, rotated credentials, then
  failed refresh and cleared local data after browser revocation. Used the
  memory provider and simulated storage. No external SMS or new service.
- Clean staged make check passed with 82 Flutter tests, web build, analyzer,
  22 server tests, 23 subtests, deployment, static and security checks.
  Android ARM64 debug kernel bundles for the app and vault tests compiled.
  No APK or real Keystore execution. No new schema, dependency or strings.
  Recheck docs, whitespace and Gitleaks after logging. Daybreak unavailable.
- Verify hosted CI. Next exercise PIN attempt persistence, startup relock and
  cleanup across separate Android test processes on a disposable emulator.
  A failed erase warning in this change applies to the running app. Storage
  behavior after OS termination still requires separate verification.

## 2026-12-26 · T2 two-process restart check

- Verified main at c567c0e and hosted run 51908628861.
  Require a locked restart, the original synthetic pair,
  four remaining attempts after one miss, offline unlock and local deletion.
  Reviewed Flutter 3.50.4 test.dart and integration_test_device.dart. Retain
  the test install only between preparation and verification. See the
  [test procedure](local-development.md) for safety limits.
- flutter test --no-pub test/android_session_test.dart --plain-name restart
  failed on the missing helper. A corrupt-record case later surfaced raw
  decoder input. Map that to a generic state error. All 15 session tests
  passed after the fix, including missing and unrelated records. In a
  disposable harness two separate flutter test processes passed prepare
  and verify using a file-backed fake channel with only synthetic records.
  Checked the resulting empty store. No production storage fallback added.
- A command probe first failed on missing tools/test-android.sh. bash -n
  and a disposable command simulation then passed. It rejected non-emulators,
  refused an existing installation, stopped on preparation failure and ran
  the three invocations in order on the success path. Actual adb devices
  was empty. bash tools/test-android.sh emulator-5554 failed before install
  as expected. Both ARM64 flutter build bundle debug kernels compiled.
- Reviewed the diff and data guards. Clean staged make check passed with
  84 Flutter tests, web build, analyzer, 22 server tests, 23 subtests, Ruff,
  mypy, deployment and security checks. Recheck docs, whitespace and secrets.
  No migrations or dependencies changed. Daybreak still lacks credits.
- Confirm hosted CI. Next provision an isolated disposable Android emulator
  on a standard public GitHub runner with read-only permissions and existing
  SDK licenses. Run the vault and restart suites there. Do not count host
  simulations as Android Keystore or OS restart evidence.

## 2026-12-26 · T2 hosted Android verification job

- Verified main at 6d5ea67 and successful hosted run 51909131520. Require a
  read-only job on a standard public Linux runner, no persisted checkout
  credentials, no new license acceptance and no emulator internet access.
  Run only on this repository's public main pushes. No APK publication.
- Checked [runner support](https://docs.github.com/en/actions/reference/runners/github-hosted-runners),
  [standard public runner usage](https://docs.github.com/en/billing/concepts/product-billing/github-actions),
  [sdkmanager](https://developer.android.com/tools/sdkmanager) and the official
  Google repository2-3.xml and sys-img/android/sys-img2-3.xml catalogs.
  Select stable emulator 37.3.10 and API 36 default x86_64 image revision 2.
  Use the existing SDK license. Stop on version drift. Only the emulator
  service receives the KVM group and its networking is limited to loopback.
  The separate Android builder needs public SDK and Gradle downloads.
  The original isolated Flutter container and make check remain mandatory.
- A disposable workflow test failed on the missing android job. The job
  contract, checksum-verified actionlint 1.7.12 and bash -n passed after
  implementation. Simulated SDK commands tested missing license, version
  mismatch, wrong ref and successful preparation. Local start refused
  absent KVM. No hosted emulator evidence until this commit runs.
- Tested the extracted SDK setup with cached archives in a separate network
  namespace. Tar initially failed on ownership mapping. With the caller's
  non-root UID, bash tools/fetch-flutter.sh verified the SDK and 12 additional
  packages and bash tools/client.sh setup completed offline.
- Reviewed the diff. Clean staged make check passed with 84 Flutter tests,
  web build, analyzer, 22 server tests and 23 subtests, deployment checks
  and security scanners. Recheck docs, whitespace and secrets. No new app
  dependencies, schema, production credentials or external test accounts.
  Daybreak still reported exhausted credits.
- Next inspect both hosted jobs on this revision, resolve the first failure
  and confirm native Keystore and process restart before completing T2.

## 2026-12-26 · T2 hosted Android platform tools

- Verified main at 82285d2. In run 51909681164 the new job installed the
  pinned Android SDK components and prepared Flutter successfully. Boot
  failed at tools/ci-android.sh line 24 with adb not found (127). The native
  tests did not run. The foundation job passed including service checks.
  The fix must locate adb in both subsequent Android job steps.
- A disposable SDK path test with a restricted PATH first failed to resolve
  adb from the job path. Check for the executable during install and append
  platform-tools to GITHUB_PATH. The same probe then resolved the SDK binary
  and adb version passed. Rechecked the install guards, missing KVM refusal,
  bash -n, diff and credential boundaries. No change to emulator privileges.
- Additional coverage on the same app code used flutter test --coverage
  --no-pub, 84 tests and 866/898 reported lines. This is the host LCOV
  inventory including generated translations, excluding web-only imports.
  A temporary Python line tracer over top-level accounts and config modules
  excluding tests recorded 652/658 executable lines excluding line zero.
  manage.py makemigrations --check --dry-run reported no drift. On isolated
  PostgreSQL 17.12 manage.py test accounts passed all 56. pytest passed
  22 tests and 23 subtests. These are scoped line counts, not branch coverage.
- Clean staged make check passed including web build, analyzer, 84 Flutter
  tests, server tests, deployment, static and security checks. Recheck docs,
  whitespace and secrets. Daybreak usage again returned credits_exhausted.
- Next verify both hosted jobs, especially emulator boot and the three
  Android integration invocations. Keep T2 open until verified.

## 2026-12-26 · T2 Android emulator service startup

- Recovered main at 0721fb4 from the exact GitHub archive after scratch
  cleanup and a Git TLS error. Matched tree d825862. Hosted run 51910388419
  passed the foundation checks, both SDK preparations and adb startup.
  The emulator service was launched, then systemctl returned 4 after two
  seconds. The native tests did not run. Its original exit cause is unknown.
- Require execution confirmation, explicit AVD and private runtime paths
  for the non-root service, and a limited diagnostic on early service exit.
  Checked Android's [environment variables](https://developer.android.com/tools/variables)
  and [systemd-run](https://www.freedesktop.org/software/systemd/man/latest/systemd-run.html)
  on collection of failed units. Rebuilt the uncommitted diagnostic change.
- A disposable shell test simulating status 4 failed on missing diagnosis.
  Retest passed for a synthetic KVM error, no disclosure of an unrelated
  line, successful boot, network isolation and no privilege escalation.
  bash -n and git diff --cached --check passed. Reviewed the diff. No
  permission change or raw emulator journal in output.
- Initial make check ran before the offline cache finished loading and
  could not resolve hashlib. Verified all 12 pub archive hashes with
  sha256sum -c. Reran clean staged make check with loopback-only Flutter.
  84 Flutter tests, web build, analyzer, 22 server tests, 23 subtests,
  Ruff, mypy, deployment checks and configured security scanners passed.
  Recheck documentation, whitespace and secrets. Daybreak reported
  exhausted credits. No native execution in this workspace.
- Next inspect both hosted jobs and resolve the first reported failure.
  Verify Keystore, relock and the spent attempt across two Android runs
  before completing T2.

## 2026-12-26 · T2 emulator registration and system image lookup

- Main 6ddf513 surfaced an AVD path failure on run 51973631024. The
  Android service exited with status 1. The category did not distinguish
  missing registration from an unresolved SDK image. The foundation job passed.
  No native tests ran.
- Require the SDK tools and service to use matching Android directories.
  Checked [Android environment variables](https://developer.android.com/tools/variables)
  and the [emulator CLI](https://developer.android.com/studio/run/emulator-commandline).
  Set explicit per-job user, emulator and AVD homes. Pass both SDK paths
  identically and check the registration, config and emulator -list-avds
  before boot. Distinguish the two failure categories in future reports.
- A disposable fake SDK test with a conflicting inherited AVD directory
  first failed with an unexpected registration directory. It passed after
  the fix, including rejection of a missing registration at startup, a
  simulated early failure and a simulated successful boot. bash -n and
  git diff --cached --check passed. Reviewed the diff, path boundaries
  and the unchanged loopback-only, non-root service restrictions.
- Clean staged make check passed with 84 Flutter tests, web build, analyzer,
  22 server tests, 23 subtests, deployment, static and security checks.
  Recheck docs, whitespace and Gitleaks. No local KVM or Daybreak credits.
- Verify both hosted jobs on this revision. Confirm the actual AVD is
  listed and boots, then require a passing native vault suite and both
  restart invocations. Fix the first unmet condition before closing T2.

## 2026-12-26 · T2 native vault failure isolation

- Verified main at 0e72527. In hosted run 51974236486 the foundation
  checks passed. AVD registration, boot, debug APK build and installation
  succeeded. The first three tests then failed at AndroidVault._guard
  on the initial containsKey or PIN read. No restart invocation ran.
- Keep application errors generic. Require a separate read-only diagnostic
  on a reserved test key after the unchanged app tests, with no raw errors
  or credential values in CI. Checked the pinned plugin's MethodRunner
  handling. Its PlatformException may contain an entire Java stack.
- flutter test --no-pub test/android_vault_test.dart first failed on the
  missing helper. After implementation all six passed including the
  non-disclosure and read-only assertions. Permit only fixed exception
  labels and bounded positions in known plugin source files. Reviewed the
  diff and test scope. No changes to production code, storage policy,
  reset behavior, dependencies or Android privileges.
- Clean staged make check passed with 85 Flutter tests, web build, analyzer,
  22 server tests, 23 subtests, static and deployment checks and security
  scanners. Recheck docs, whitespace and Gitleaks. Daybreak unavailable.
- Next inspect the hosted secure storage plugin read result. Trace the
  reported failure to the pinned source, fix the first confirmed cause
  without clearing storage or weakening security, then rerun all three
  Android invocations. T2 remains open.

## 2026-12-26 · T2 Android plugin registration

- Verified main at ba3fcde. Hosted run 51975399490 passed foundation checks.
  Maven Central returned 429 on a Kotlin dependency. Retried only the
  Android job at the same revision. The debug app installed, all three
  app tests failed on first storage access and the new read-only test
  reported missing plugin registration. No native restart evidence yet.
- Require Flutter to register both secure storage and integration_test
  before --no-pub builds and preserve offline, locked dependency resolution.
  Checked the pinned SDK's packages.dart and project.dart. Flutter pub get
  regenerates platform tooling. Plain dart pub get had left the Android
  registrant absent in a local clean setup.
- Added a registration check and ran bash ../tools/client.sh setup in
  client. It failed on the missing generated Java file. Switched only
  application package resolution to flutter --no-version-check pub get
  --offline --enforce-lockfile. The same setup passed and generated both
  expected registrations. In a separate staged copy with an inconsistent
  lockfile, setup failed and the lockfile SHA-256 remained unchanged.
- Reviewed the diff and generated registry. No generated file, library,
  permission, lock change or production fallback added. bash -n and clean
  staged make check passed with 85 Flutter tests, web build, analyzer,
  22 server tests, 23 subtests, Ruff, mypy, deployment checks and configured
  security scans. Recheck docs, whitespace and secrets. Daybreak credits
  exhausted.
- Next review both hosted jobs. Require all four vault tests, prepare and
  verify on the same Android installation before T2 completion. Keep
  failures visible and retry transient package throttling on the same SHA.

## 2026-12-26 · T2 verified on Android and web

- The checklist check initially found the sessions, logout, revocation and
  PIN item open. Marked it complete and corrected two stale future-tense
  statements in the authentication decision. Reviewed the diff and verified
  all three T2 items are checked.
- Reviewed both jobs and logs for [run 51976800776](https://github.com/membli7/ideal-invention/actions/runs/51976800776)
  on 404229d. Foundation checks passed including isolated PostgreSQL 19,
  Redis and Celery. The debug APK installed on an API 36 x86_64 emulator.
  All four integration tests passed, covering native storage, fake OTP
  sign-in, relock, token rotation and cleanup, and incorrect PIN recovery.
  Prepare and verify each passed across process stops on the same install.
  Startup was locked, four attempts remained after one failure, offline
  unlock worked and the test removed its records.
- Together with the earlier expiry, replay, rate limit and revocation tests
  this closes T2. Clean staged make check passed including 22 server tests,
  23 subtests, 85 Flutter tests, web build, analyzer, Ruff, mypy, deployment
  checks, Bandit, Gitleaks, Semgrep, OSV and pip-audit. No real SMS or
  production data used. Physical phone latency and abrupt power loss remain
  unverified. Daybreak credits exhausted.
- Next verify hosted checks on this documentation change and begin T3
  with a failing test for missing endpoint permission matrix entries.

## 2026-12-26 · T3 endpoint coverage

- Require an explicit path, handler, method and anonymous expectation for
  every route. The initial empty inventory and flat walk failed both tests.
  After implementing nested discovery, python -m pytest -q
  tests/test_permission_matrix.py passed 4 tests and 97 subtests. In a
  disposable checkout an unlisted nested alias correctly failed the build
  check, identifying its path. Reviewed all ten routes and the API notes.
- Exercised eight methods with CSRF and repeated every write without it.
  No OTP delivered. Documented account and public route exceptions. On
  isolated PostgreSQL 17.12, manage.py migrate and makemigrations --check
  --dry-run succeeded and manage.py test accounts passed 56 tests.
- Clean staged make check passed including 26 server tests, 120 subtests,
  85 Flutter tests, web build, analyzer, deployment, type, lint and security
  checks. Daybreak still reports exhausted credits.
- Next implement the shop and membership schema with enforced role and
  scope checks. Tenant isolation, owner and attendant tests, runtime role,
  audit events and hosted checks for the new matrix remain open.

## 2026-12-26 · T3 read-only shop isolation

- Verified both [hosted T2 closure jobs](https://github.com/membli7/ideal-invention/actions/runs/51978000439)
  on 154b2d6. Confirmed main at 29a245f before preparing the schema.
- Require active membership, restrict discovery to one's own shops and
  confine a selected shop even when the account owns several. The runtime
  tests first failed on missing models. After schema creation they failed
  on missing SELECT and row security. Added forced policies, SELECT only,
  explicit ORM filters and transaction-local identity and shop scope.
  Reviewed SQL, grants, role separation, rollback paths and the diff.
- In disposable PostgreSQL 17.12, manage.py migrate applied the new schema
  after the accounts migrations. The empty Django test database also
  migrated. manage.py makemigrations --check --dry-run reported no drift
  and manage.py test accounts passed 56 tests. The shops.runtime_checks
  unittest suite passed six tests as shop_app, including no context,
  inactive access, multi-shop filtering, nested scope, connection reuse
  and exact insufficient-privilege errors on writes. Separate synthetic
  SQL checks rejected a blank name, duplicate membership and unknown role.
- sh -n tools/check_services.sh and clean staged make check passed with
  26 server tests, 120 subtests, 85 Flutter tests, web build, static
  analysis, framework deployment checks and configured security scans.
  Daybreak credits exhausted. No production services or data used.
- Next verify hosted PostgreSQL 19 and Android jobs. Add failing T3 tests
  for role-specific actions inside shop_scope. Tenant mutation policies,
  audit events and browser and bearer shop endpoints remain open. No
  shop write permission granted to the application yet.

## 2026-12-26 · T3 per-shop role checks

- Confirmed [both hosted matrix jobs](https://github.com/membli7/ideal-invention/actions/runs/51978472123)
  passed on 29a245f. Main was d980b6a before this step.
- Require a typed action and the current membership's stored role.
  The initial deny-all policy failed eight action cases and the database
  tests failed because shop_scope did not accept an action. Added explicit
  owner and attendant permissions, rejected unknowns and tested one
  account with different roles in two shops. Reviewed all call sites and
  the diff. No changes to grants or client inputs.
- python -m pytest -q tests/test_shop_permissions.py passed two tests and
  18 subtests. A local Python trace hit 26 of 26 executable source lines
  in shops/permissions.py only. Corrected a strict mypy fixture annotation.
  Fresh PostgreSQL 17.12 migrations and schema drift check passed. Ran
  manage.py test accounts (56 passed) and shops.runtime_checks as shop_app
  (eight passed). Clean staged make check passed including 28 server tests,
  138 subtests, 85 Flutter tests, web build, analyzer, mypy, lint,
  deployment and security checks. Daybreak credits exhausted.
- Next confirm hosted jobs including PostgreSQL 19. Write failing tests
  for append-only shop audit events, denial logging and cross-shop access.
  Shop creation, staff mutations, browser and Android endpoints and their
  object-level tests remain open. The role policy alone does not implement
  or test future sales and receiving operations.

## 2026-12-26 · T3 append-only role denial history

- Verified [both hosted jobs](https://github.com/membli7/ideal-invention/actions/runs/51979164727)
  on d980b6a, including all six isolation checks on PostgreSQL 19.
  Reviewed the current remote at 0d6cd17 and the staged diff.
- Require one durable event for a denied owner action by a current
  attendant. Tests failed on the missing audit app, then missing privileges,
  then AuditEvent.DoesNotExist. Added forced policies and committed the
  denial before raising PermissionError. The caller never enters the
  protected block. Restricted history to owners of the selected shop.
- On isolated PostgreSQL 17.12, manage.py migrate succeeded from empty
  and after migrating a checkout of the actual previous tree. No drift
  from manage.py makemigrations --check --dry-run. manage.py test accounts
  passed 56 tests. shops.runtime_checks passed ten tests as shop_app on
  both paths. Verified denied updates, deletes, forged attribution and
  cross-shop access. No request data or credentials in events.
- Clean staged make check passed including 28 server tests, 138 subtests,
  85 Flutter tests, web build, lint, strict typing, deployment checks and
  configured security scans. Daybreak remains unavailable due to credits.
- Next verify the hosted PostgreSQL 19 and emulator jobs, then write
  failing tests for authenticated GET /shops with browser and Android
  credentials. Include expired and revoked devices, unrelated shops,
  invalid parameters and the route matrix. Staff and shop writes, other
  sensitive audit event types and full endpoint coverage remain open.

## 2026-12-26 · T3 authenticated shop list

- Verified both [hosted role checks](https://github.com/membli7/ideal-invention/actions/runs/51979623802)
  on 0d6cd17. Main remained at 52af3e0 before this step.
- Require GET /shops to return only the caller's active shops, with no
  financial fields. Runtime tests first failed on missing account privileges
  and 404. Added grants for existing login operations, restricted updates
  to named account columns and verified identity edits and deletion grants
  are denied. The new route failed the inventory check before its entry.
  Reviewed the SQL, both authentication paths, signed per-user cursors,
  scoped queries, test fixtures and diff. No shop write grants added.
- In disposable PostgreSQL 17.12, manage.py migrate passed from empty and
  from the previous tree. No schema drift. manage.py test accounts passed
  56 tests. Both paths passed all 16 runtime tests as shop_app including
  fake OTP and CSRF, bearer, empty list, inactive membership, expiry,
  revocation, mixed credentials, unexpected input and cursor tampering.
  Local executable-line trace for runtime checks only reached 48/49 scope,
  25/26 permissions, 21/21 listing and 32/33 shop HTTP lines.
- Fixed test header types flagged by strict mypy. sh -n tools/check_services.sh
  and clean staged make check passed with 28 server tests, 147 subtests,
  85 Flutter tests, web build, analyzer, lint, typing, deployment checks
  and configured security scans. Daybreak credits exhausted.
- Next verify hosted PostgreSQL 19 and Android for this step. Then test
  idempotent shop creation, including owner bootstrap, denied attendant
  attempts and atomic audit history. No shop mutations or staff management
  enabled yet. T3 remains open.

## 2026-12-27 · T3 atomic shop creation service

- Reconciled main and its downloaded tree at 00cd40c. Verified both
  [hosted jobs](https://github.com/membli7/ideal-invention/actions/runs/51980821900)
  passed. No local changes to recover. Daybreak reports exhausted credits.
- Require one shop, one owner and one audit event even after concurrent
  retries. First the new tests failed on a missing service, then the runtime
  role lacked request-table permissions. Verified the migration role's
  forced policies, trigger execution rights and account-scoped grants.
  Reviewed the diff and documented first-shop eligibility and request replay.
- On signed-index PostgreSQL 17.12 in an isolated loopback namespace,
  manage.py migrate succeeded from empty and over the actual prior schema.
  manage.py makemigrations --check --dry-run found no drift. manage.py test
  accounts passed 56 tests. Both paths passed 22 runtime tests as shop_app,
  including concurrent retries, conflict, rollback, foreign ID collision,
  direct grant checks and attendant denial.
- sh -n tools/check_services.sh and clean staged make check passed including
  28 server tests, 147 subtests, 85 Flutter tests, web build, analyzer,
  strict typing, deployment checks and configured security scanners.
- Next verify hosted PostgreSQL 19 and Android. Add failing POST /shops
  HTTP and permission matrix tests for both authentication methods. This
  step adds no HTTP write path. Staff management and other audit types
  remain outstanding.

## 2026-12-27 · T3 POST /shops

- Started from 5de9f75. Require browser and Android creation with CSRF,
  exclusive credentials and no ownership fields. The updated method matrix
  failed seven subtests and the HTTP suite recorded eight failures on 405.
  Added POST beside GET on the same route. Reviewed the diff and confirmed
  the matrix still checks every unsupported method and every write's CSRF.
- With disposable PostgreSQL 17.12, manage.py migrate and the migration
  drift check passed. manage.py test accounts passed 56 tests. All 25
  runtime tests passed as shop_app, including browser creation replayed
  from Android, changed payload conflict, missing and revoked credentials,
  wrong role, extra fields, malformed IDs, content and size checks.
  Rechecked the upgrade path with the previous schema. A local Python
  line trace hit 31/32 creation and 50/51 shop HTTP executable lines.
- sh -n tools/check_services.sh and clean staged make check passed with
  28 server tests, 148 subtests, 85 Flutter tests, web build, analyzer,
  Ruff, mypy, deployment checks and configured security scans. No new
  schema or public route. No physical phone or real SMS. Daybreak credits
  remain exhausted.
- Next verify hosted jobs and test owner-only GET /shops/{shop_id}/audit,
  including denied and unrelated users and scoped pagination. Staff
  membership operations and additional sensitive audit types remain open.

## 2026-12-27 · T3 owner audit history

- Started at 2dfbf0c. The hosted database and foundation checks passed
  for 5de9f75. Require owner-only history, no contact or request content
  and pagination bound to the caller and selected shop.
- Both HTTP tests failed on 404 before implementation. The route inventory
  then rejected the new path until its entry was added. The matrix passed
  4 tests and 116 subtests. Reviewed authorization order, field selection,
  cursor validation, descending timestamp and UUID order, diff and routes.
- Disposable PostgreSQL 17.12 migrate and schema drift checks passed.
  manage.py test accounts passed 56 tests. All 27 runtime tests passed on
  fresh and upgraded databases, including empty responses on denial,
  revoked credentials, invisible shops, event attribution, distinct pages
  and rejection of altered or cross-shop cursors.
- sh -n tools/check_services.sh and clean staged make check passed with
  28 server tests, 157 subtests, 85 Flutter tests, analyzer, web build,
  strict typing, lint, deployment checks and configured security scans.
  No schema change. Daybreak exhausted. Hosted results on this revision
  remain unverified until after push.
- Next verify the hosted checks and test owner-only membership listing.
  Require selected-shop scope without widening ordinary self-only queries.
  Staff mutations and account-level revocation history remain open.

## 2026-12-27 · T3 selected shop staff listing

- Reconciled main at 6fab285. Both [creation service jobs](https://github.com/membli7/ideal-invention/actions/runs/52042135761)
  passed. Require owner-only membership lists even when an account owns
  another shop. Three tests first failed on missing HTTP routes and
  self-only membership reads. Kept the existing self-only policy and
  limited additional reads to explicit staff scope plus an active owner
  check in the selected shop. Reviewed the SQL, query fields and diff.
- On disposable PostgreSQL 17.12, manage.py migrate passed on an empty
  database and after the previous tree. No migration drift. manage.py
  test accounts passed 56 tests. All 31 runtime tests passed on both
  paths. Setting the staff flag alone did not authorize an attendant.
  Checked inactive rows, foreign shops, stale scope, paging and projection.
- sh -n tools/check_services.sh and clean staged make check passed with
  28 server tests, 166 subtests, 85 Flutter tests, web build, analyzer,
  strict typing, deployment and security checks. No new write permissions.
  Daybreak remains unavailable due to credits.
- Next verify hosted PostgreSQL 19 and Android. Test idempotent attendant
  grants, removal, authorization on the next access and atomic audit
  attribution. Keep self-grants and owner changes forbidden. Account
  revocation history and the T3 completion review are still pending.

## 2026-12-27 · T3 attendant access changes

- Confirmed 961b841 and successful hosted checks for [shop creation](https://github.com/membli7/ideal-invention/actions/runs/52042528322)
  and [audit history](https://github.com/membli7/ideal-invention/actions/runs/52042910799).
  Require an active owner, no self-changes or ownership transfers and
  atomic history for each grant and removal. First failed on the missing
  service then on missing access to the request table.
- Added account locks in UUID order and actor-scoped immutable requests.
  Reviewed SQL, privilege boundaries, role checks and the diff. No direct
  membership write granted. Confirmed a false actor and wrong shop were
  denied. Replaying a grant after removal left access revoked.
- Disposable PostgreSQL 17.12 manage.py migrate passed from empty and
  from the previous tree. No drift. manage.py test accounts passed 56.
  All 35 runtime tests passed on both paths, including rollback, reactivation
  and simultaneous submissions producing one membership and grant event.
- sh -n tools/check_services.sh and clean staged make check passed with
  28 server tests, 166 subtests, 85 Flutter tests, web build, analyzer,
  lint, type, deployment and configured security checks. Daybreak credits
  exhausted.
- Next verify hosted results, then add failing POST memberships tests and
  include the subject membership ID on successful staff history entries.
  No HTTP staff changes yet. Device revocation history remains pending.

## 2026-12-27 · T3 POST memberships

- Verified remote caab07b. Require current owner authority, CSRF, canonical
  account IDs, explicit grant or revoke and immutable audit attribution.
  Updated matrix tests failed seven method cases. New runtime tests failed
  nine cases on 405 before the endpoint was connected.
- Added the two approved operations and subject membership UUID only on
  successful staff events. Reviewed field filtering, history projection,
  response handling and the diff. The same bearer received 404 before
  assignment, 403 as an attendant and 404 after revocation. Replaying an
  old grant left access revoked. No owner changes or phone searches.
- Disposable PostgreSQL 17.12 migrations and drift check passed.
  manage.py test accounts passed 56 tests. All 37 runtime checks passed
  on fresh and upgraded databases. The route matrix passed four tests
  and 126 subtests. sh -n tools/check_services.sh and clean staged make
  check passed with 28 server tests, 167 subtests, 85 Flutter tests, web
  build, analyzer, typing, deployment and security checks. No schema change.
- Next verify hosted jobs and test account-wide device revocation history
  for logout, revocation and Android refresh replay. Keep this separate
  from shop-visible events. T3 review and Daybreak evidence remain open.

## 2026-12-27 · T3 device revocation evidence

- Confirmed b6bb7a5 and [hosted membership read checks](https://github.com/membli7/ideal-invention/actions/runs/52043313009).
  Require one private account event for each first revocation, including
  refresh replay and logout. Missing model, then two count failures and
  a missing event reproduced before the trigger. Retested retries, rollback,
  rejected reactivation, foreign device denial and no shop-visible access.
  Reviewed the diff and grants. No historical events invented.
- Isolated PostgreSQL 17.12 manage.py migrate passed from empty and after
  the previous checkout. No schema drift. manage.py test accounts passed
  59 tests. All 38 runtime tests passed on both migration paths. A separate
  Python line trace first used the wrong allowed host. Reran with testserver
  before Django setup. All 38 integration tests plus permission and matrix
  tests passed. Trace hit 464/472 executable lines in shops and audit
  outside tests and migrations, including 26/26 in permissions.py.
- Clean staged make check passed with 28 server tests, 167 subtests,
  85 Flutter tests, web build, analyzer, lint, strict typing, deployment
  and configured security scans. Daybreak credits exhausted. No real
  account, phone or provider involved.
- Next verify hosted PostgreSQL 19 and Android. Review T3 acceptance
  against the permission matrix, runtime grants and threat register.
  Do not advance to T4 with a failed or missing required check.

## 2026-12-27 · T3 isolation and audit verification

- Recovered main at 7c448e1 after scratch cleanup. The archive matched
  GitHub tree 968fb46. Both jobs passed for [membership changes](https://github.com/membli7/ideal-invention/actions/runs/52044110798)
  and [device audit](https://github.com/membli7/ideal-invention/actions/runs/52044484429).
- Require active forced row security on all six registered shop and audit
  tables and no access to owner or bypass roles. Reproduced three checked
  tables instead of six. Extended the checks to all six and verified the
  effective role, grants and public schema creation restriction.
- In isolated PostgreSQL 17.12, manage.py migrate from empty and from
  b6bb7a5 passed. No drift from makemigrations --check --dry-run. Both
  paths passed 39 restricted role tests. manage.py test accounts passed
  59 tests. pytest -q tests/test_permission_matrix.py tests/test_shop_permissions.py
  passed six tests and 144 subtests. In disposable copies an extra nested
  route and a swapped handler each failed the matrix. Reviewed the diff,
  13 routes, 15 method combinations and threat register.
- Clean staged make check passed with 28 server tests, 167 subtests,
  85 Flutter tests, analyzer, web build, typing, lint, deployment checks,
  Bandit, Semgrep, pip-audit, OSV and Gitleaks. Daybreak still reported
  exhausted credits. No production role or physical phone tested. Future
  sales and receiving endpoints need their own role and field tests.
- Next verify hosted PostgreSQL 19, Redis and Android on this revision.
  Once green start T4 by proving a missing Swahili key fails the build.
  Gate 1 still needs the T2–T4 audit after the app shell.

## 2026-12-27 · T4 language selection

- Verified [both T3 jobs](https://github.com/membli7/ideal-invention/actions/runs/52073369845)
  on 434ff09. Hosted logs confirmed 59 account tests, 39 restricted role
  tests, HTTPS and Celery, four Android integration tests and both restart
  runs. The downloaded tree matched 173a825 and passed make check again.
  A separate local trace of the database suites and pytest hit 1,134/1,148
  executable lines in top-level accounts, config, shops and audit modules
  outside tests and migrations, including all 26 permission lines.
- Require nonblank matching translations and a 48 by 48 minimum language
  switch without restarting authentication. In a disposable copy gen-l10n
  only warned for missing appTitle. The new flutter test --no-pub
  test/localization_test.dart failed on that omission, missing newCode in
  either language and blank Swahili text. All 37 real message pairs passed.
- The browser and shell tests initially failed on the missing switch. The
  first layout put Swahili device confirmation below the screen. Combined
  refresh with the device heading and reduced card spacing. The new PIN
  test timed out using the simulated clock for hashing. Used the existing
  asynchronous authorization helper. All 30 focused tests passed at the
  tested sizes, including 320 by 568. No extra code request, early token
  storage or skipped confirmation. Selection lasts until the app restarts.
- Reviewed the diff. flutter test --coverage --no-pub passed 89 tests,
  887/919 reported host lines. Clean staged make check passed including
  web build, analyzer, 28 server tests and 167 subtests, strict typing,
  deployment checks and configured scans. No new dependencies, schema
  changes or routes. Swahili needs fluent review. Daybreak unavailable.
- Next verify hosted jobs and test exact KES cents and Nairobi date
  rollover in both languages. Navigation and the four shell states
  remain open. Gate 1 audit follows T4.

## 2026-12-27 · T4 money and date display

- Verified main bd2e722. Require English and Swahili display without
  floating point conversion, including negative cents and Nairobi day
  boundaries. flutter test --no-pub test/shop_format_test.dart initially
  failed on the missing formatter. Centralized device timestamps. Kept
  amounts in integer cents and added a localized KES template.
- Checked the pinned Flutter and locale sources, Dart number representation
  and zdump -v Africa/Nairobi. Both locales passed the year and leap-day
  rollover, UTC-only input and exact cents cases including the native
  signed minimum. All 13 focused format, translation and browser tests
  passed. A disposable dart compile js and Node probe using the same
  cents code preserved the maximum safe value and rejected both unsafe
  boundaries. No financial endpoint exists yet. Verify wire precision
  when adding one. See the [accounting decision](decisions/accounting.md).
- Reviewed the diff. Clean staged make check passed with 91 Flutter tests,
  analyzer, web build, 28 server tests, 167 subtests, Ruff, strict mypy,
  deployment checks and configured scanners. No new schema, dependencies
  or public access. Swahili needs review. Daybreak credits exhausted.
- Next verify the [language jobs](https://github.com/membli7/ideal-invention/actions/runs/52074667557)
  and this revision. Continue T4 with the authenticated shop list, shell
  navigation and separate loading, offline, error and empty states.

## 2026-12-27 · T4 signed-in shop directory transport

- Verified main 78eefff. The language foundation job passed. Require
  GET /shops only on the configured HTTPS origin, no redirects, the
  browser session or Android access token, bounded pages, no cached
  list and no shop names from a locked Android session.
- flutter test --no-pub test/shop_page_test.dart failed first on the
  missing reader. The Android session tests failed on the missing method.
  Reviewed URL construction, bearer use, response limits, parsing,
  timeout and lock handling. No platform exception text shown. Rechecked
  late responses after lock and interruption while reading secure storage.
- All 48 focused transport, session and device tests passed using test
  clients. The clean staged make check passed with 101 Flutter tests,
  web build, analyzer, 28 server tests, 167 subtests, static checks,
  deployment checks and configured scanners. No migration, additional
  service or permission change. Daybreak credits exhausted.
- Next verify the pending hosted jobs, connect navigation to the
  authenticated list and test all four states in both languages. No
  live service or physical device tested. This reader has no offline
  storage. T10 remains responsible for offline recording.

## 2026-12-27 · T4 authenticated navigation and screen states

- Verified main 40b4179 and [both language jobs](https://github.com/membli7/ideal-invention/actions/runs/52074667557).
  Both [formatting jobs](https://github.com/membli7/ideal-invention/actions/runs/52075050796) passed.
  Require a readable shop list after login on web and after PIN on
  Android. Show loading, empty, connection and error states separately.
  Keep names out of inactive screens and clear the page on refresh.
- Four new browser and Android widget tests failed on missing navigation.
  A quick failure escaped a FutureBuilder during retry. Catch failures
  in the initiating operation. A second tap before the next frame then
  interrupted loading. Ignore overlapping requests and keep the existing
  transport guards. Desktop target tests found heights of 32 and an icon
  width of 40. The text, back, refresh and pagination controls now pass
  the 48 logical pixel checks. Verified both languages at 320 by 568.
- flutter test --coverage --no-pub passed 107 tests with 1,071/1,111 host
  lines and all 60 directory lines hit. Confirmed 48 matching messages,
  placeholder metadata and Swahili review markers. In a disposable test
  outside the repo, flutter test --no-pub test/peer_test.dart passed for
  three synthetic accounts against the real Django API on loopback HTTPS,
  PostgreSQL 17.12 and shop_app. Used local fake SMS. Each Android client
  transport saw exactly its active shops and logged out.
- Reviewed the staged diff. Clean staged make check passed with 107 Flutter
  tests, web build, analysis, 28 server tests and 167 subtests, type,
  deployment and configured security checks. No new migration or endpoint.
  No fluent review, phone test or Daybreak scan. Offline display here
  does not implement T10. An expired access session prompts sign-in.
- Next verify outstanding hosted jobs on main, then audit T2 through T4
  in docs/audits/02.md. Keep Gate 1 open until the review, retests and
  all required checks pass. No stock work before that.

## 2026-12-27 · Gate 1 defensive review

- The GitHub archive for f916bcf matched 3491253 and passed make check
  again. Both [directory transport jobs](https://github.com/membli7/ideal-invention/actions/runs/52075435361)
  passed on 40b4179. Reviewed authentication, isolation and the client
  against the threat register. See [audit 02](audits/02.md).
- A temporary evidence test first reported the missing review. A second
  check found the API table named the wrong Android refresh route.
  Corrected the table. Retests matched the registered handler and verified
  audit structure, threat references and links. Reviewed the diff.
- Isolated PostgreSQL 17.12 manage.py migrate, makemigrations --check --dry-run
  and test accounts passed with 59 tests, plus 39 tests as shop_app.
  Read-only catalog checks passed for all four elevated functions and six
  shop and audit tables. Settings and main manifest checks passed. The
  focused flutter test --no-pub rerun passed 68 tests.
- Clean staged make check passed with 107 Flutter tests, 28 server tests,
  167 subtests, web build, analyzer, lint, typing, deployment and configured
  scanners. No open Critical or High within scope. Two Low follow-ups for
  T10 and T18. Daybreak still reports credits_exhausted. No physical
  device, external provider, human or release testing claimed.
- The navigation foundation job passed. Next verify Android in
  [navigation CI](https://github.com/membli7/ideal-invention/actions/runs/52075905469)
  and both jobs on the audit commit. Only after those pass, start T5
  with failing tests for product fields, invalid prices, role restrictions
  and duplicate barcodes within one shop versus separate shops.

## 2026-12-27 · Gate 1 verified and T5 product schema

- Remote main was ecda0d7, tree 98277fe. The earlier uncommitted draft
  was absent. Rebuilt the tests and schema from the checked archive.
  The [navigation](https://github.com/membli7/ideal-invention/actions/runs/52075905469)
  and [audit](https://github.com/membli7/ideal-invention/actions/runs/52076474077)
  workflows each passed both jobs. Audit CI confirmed 59 account tests,
  39 restricted tests, web build, Redis, Celery and HTTPS, four Android
  tests and both restart steps. [Gate 1](audits/02.md) passed with two
  Low follow-ups for T10 and T18 and no open Critical or High in scope.
- Require owner-only product creation, scoped reads, exact price and
  reorder bounds, and barcode uniqueness per shop including archives.
  See [catalog assumptions](decisions/catalog.md). pytest first failed
  on missing MANAGE_PRODUCTS. Runtime tests failed on missing catalog,
  then missing grants, row security and denied-action audit access.
  Added forced policies and checked all seven protected tables. Reviewed
  the diff, SQL and role checks. No update or delete grant.
- On isolated PostgreSQL 17.12, manage.py migrate passed from empty and
  from ecda0d7. makemigrations --check --dry-run found no drift. Both
  paths passed 45 restricted tests. manage.py test accounts passed 59.
  pytest -q tests/test_shop_permissions.py passed two and 19 subtests.
- sh -n tools/check_services.sh and clean staged make check passed with
  28 server tests, 168 subtests, 107 Flutter tests, web build, analyzer,
  strict typing, Ruff, deployment checks, Bandit, Semgrep, Gitleaks, OSV
  and pip-audit. Recheck docs, whitespace and secrets after logging.
  Daybreak returned credits_exhausted. No real devices or providers used.
- Next confirm hosted checks and test idempotent product creation under
  retries and conflicts with validated input. T5 stays open for service,
  API, editing, archival, search, photos, scanning, import and client UI.

## 2026-12-27 · T5 product creation service

- Verified main 39617d6 against the downloaded tree c7acda1. Require
  exact integer input, one product and one event on concurrent retries,
  and rejection of conflicting requests without revealing another shop.
  See [product creation](decisions/catalog.md).
- pytest -q tests/test_product_input.py and runtime checks first failed
  on missing modules. The first inserts then lacked audit history. An
  insert trigger with caller privileges now records the actor and product
  ID in the same transaction. A low decimal precision test reproduced
  rounding to 123500 instead of 123456.789. Construct the decimal directly
  from the digits and exponent. All three input tests and 51 subtests passed.
- Isolated PostgreSQL 17.12 manage.py migrate passed from empty and over
  39617d6. No drift from makemigrations --check --dry-run. manage.py test
  accounts passed 59. Both migration paths passed all 50 restricted
  tests, including rollback and refusal of direct history insertion.
  A separate upgrade preserved a synthetic product without inventing
  history or accepting an unbound retry. Local pytest and runtime line
  tracing hit 44/45 creation, 54/54 input and 28/28 permission lines.
- Reviewed migrations, grants, digest binding and the diff. sh -n
  tools/check_services.sh and clean staged make check passed including
  31 server tests, 219 subtests, 107 Flutter tests, analyzer, web build,
  lint, typing, deployment checks and all configured scanners. Recheck
  docs, whitespace and secrets. Daybreak credits still unavailable.
- [Schema CI](https://github.com/membli7/ideal-invention/actions/runs/52142769619) passed its foundation job including 45 PostgreSQL 19
  checks. Android still pending. No product endpoint or client yet. A disposable test of POST products
  failed on 404. Next verify hosted checks, add the route with matrix
  coverage and retest browser and Android retries, origin and role denial.

## 2026-12-27 · T5 owner product POST

- Verified main bfc8bea against tree 51f7a78. Both [schema jobs](https://github.com/membli7/ideal-invention/actions/runs/52142769619)
  passed. Require browser and Android writes with the same owner and
  CSRF rules as shop creation, no client ownership fields, safe replay
  and no duplicate event. See [the product API](api.md).
- The new runtime cases failed 11 times on 404. The unlisted route
  failed the permission matrix. Escaped bilingual names then hit 413.
  Extracted the existing principal and bounded JSON checks. Only product
  creation accepts up to 4096 bytes. The 1024-byte limits elsewhere
  remain intact. Confirmed malformed and duplicate keys, oversized data,
  wrong origin, mixed or revoked credentials and role and scope denials.
- Isolated PostgreSQL 17.12 manage.py migrate and makemigrations --check
  --dry-run passed. No schema change. test accounts passed 59 and the
  restricted suite passed 53 tests from empty and over the prior schema.
  pytest -q tests/test_permission_matrix.py passed four and 136 subtests.
  Temporary line tracing hit 30/30 product HTTP lines, 35/35 payload,
  16/17 principal and 28/28 permission lines across pytest and runtime.
- Reviewed the diff and field exposure. sh -n tools/check_services.sh
  and clean staged make check passed with 31 server tests, 229 subtests,
  107 Flutter tests, web build, analyzer, lint, types, deployment checks
  and all configured security scanners. Recheck docs, secrets and whitespace.
  No real SMS, installed client or Daybreak verification of this API.
- Next verify pending hosted jobs. Test GET products by both names and
  exact barcode with signed pagination, limited attendant fields and
  owner-only archived search. No product screens yet.

## 2026-12-27 · T5 product search

- Verified main ca73baf against tree ecedfe4. The [creation service](https://github.com/membli7/ideal-invention/actions/runs/52143377678)
  passed the foundation job including 50 PostgreSQL 19 tests under
  shop_app. Require both names, exact barcode lookup, owner-only
  archive access, role-specific fields and scoped pages.
- The GET matrix first failed seven method cases. The browser read
  failed on 405. The dedicated search tests exposed the missing listing
  service and 405 responses. Corrected a test helper that treated the
  unknown shop parameter as a path argument. Added GET alongside POST
  and documented the [filters](api.md). Reviewed query scoping,
  cursor binding, selected fields and the diff.
- PostgreSQL 17.12 manage.py migrate, makemigrations --check --dry-run
  and test accounts passed with 59 tests. All 57 restricted tests passed
  on fresh and prior schemas. The route matrix passed four tests and 136
  subtests. Temporary tracing across pytest and runtime hit 69/69 listing
  lines and 53/53 product HTTP lines. No new migration or dependency.
- sh -n tools/check_services.sh and clean staged make check passed with
  31 server tests, 229 subtests, 107 Flutter tests, analyzer, web build,
  type, lint, deployment and configured security checks. Recheck docs,
  whitespace and Gitleaks. Daybreak still unavailable. No device search
  or camera scanning claimed.
- Next verify hosted results and test versioned owner edits and archival,
  stale writes, replay and audit rollback. A disposable test already
  failed on the missing change service and table. Direct product updates
  and deletion remain forbidden.

## 2026-12-27 · T5 versioned product changes

- Matched d8ee65d to the downloaded tree bc9e328. Both [creation API jobs](https://github.com/membli7/ideal-invention/actions/runs/52143809391)
  passed. The [search foundation job](https://github.com/membli7/ideal-invention/actions/runs/52144177162)
  passed including 57 PostgreSQL 19 tests as shop_app. The Android job also passed.
  On [bfc8bea](https://github.com/membli7/ideal-invention/actions/runs/52143377678)
  the emulator connection dropped while loading a restart test. Retried
  only the failed Android job on the same SHA. It passed unchanged.
- Require an owner, current version, immutable request and one event for
  each edit or archive. Tests first failed on missing service and table,
  then missing grants and forced row security. A direct insert could set
  version 5. Enforce initial version 1. A search test failed until the
  owner could see the version. Attendant output is unchanged.
- Reviewed the diff, [change policy](decisions/catalog.md), trigger scope
  and PostgreSQL [function](https://www.postgresql.org/docs/current/sql-createfunction.html)
  and [row policy](https://www.postgresql.org/docs/current/sql-createpolicy.html)
  documentation. Checked the fixed function path, denied direct execution,
  product UPDATE and history UPDATE, DELETE, TRUNCATE and TRIGGER privileges.
  Eight tables passed the forced row security inventory.
- PostgreSQL 17.12 manage.py migrate passed from empty and after d8ee65d.
  No drift. test accounts passed 59. Both paths passed all 64 restricted
  tests including competing writes, foreign targets, forged actors, barcode
  rollback and replay after archive. A separate upgrade kept a synthetic
  product and its creation event. Replaying creation after an edit kept
  the new values. In 12 disposable two-owner races on the same version,
  each had exactly one successful edit and one event. Temporary trace hit 80/82 change service lines.
- sh -n tools/check_services.sh and clean staged make check passed with
  31 server tests, 229 subtests, 107 Flutter tests, web build, analysis,
  strict types, lint, deployment and security checks. Recheck docs,
  whitespace and secrets. No edit routes or product screens in this step.
  Next connect the edit and archive routes, cover both in the matrix,
  and verify pending hosted results. Daybreak credits remain exhausted.

## 2026-12-27 · T5 product edit and archive API

- Verified main 2e28475. Compared the tested staging tree def3070 with
  the new index. Only the preceding progress entry differed. Rechecked
  documentation and secrets with the full log.
- Require explicit owner-only POST routes with the current version,
  no extra fields and the same credentials and CSRF checks as creation.
  The new tests reported six failures on missing routes. The matrix
  then rejected both unlisted routes. Updated the UUID test helper and
  registered both paths. The matrix passed four tests and 156 subtests.
  Reviewed the routes, [request contract](api.md), diff and projections.
- In a disposable copy, PostgreSQL 17.12 manage.py migrate from empty
  and from the preceding schema and makemigrations --check --dry-run
  passed. No schema change here. test accounts passed 59. All 66 restricted
  tests passed, including browser replay of an Android edit, stale version,
  archived retry, revoked access, missing CSRF, mixed credentials and
  other-shop attempts. Tracing across pytest and runtime hit 42/42 new
  view lines after fixing the temporary trace output path.
- An additional isolated Uvicorn test with a temporary certificate,
  synthetic users and the restricted database login passed 12 loopback
  HTTPS checks across creation, replay, search, edit, archive and denial.
  No production provider, SMS, installed product UI or device exercised.
- Bandit flagged the empty default in a test helper (B107). Changed
  the absent credential to None. Clean staged make check then passed
  including 31 server tests, 249 subtests, 107 Flutter tests, web build,
  analyzer, typing, lint, deployment checks and configured scanners.
  Recheck docs, whitespace and secrets. No scanner exclusions.
- Next verify both change workflows. Stay in T5 for the Flutter product
  client, including exact fields, bounded responses and correct credential
  handling. Photos, scanning, CSV preview and safe export remain open.

## 2026-12-27 · T5 exact Flutter product page decoding

- Confirmed main 3357479 and downloaded tree f35e773. Require exact
  cents and thousandths, bounded pages and distinct owner and attendant
  projections. flutter test --no-pub test/product_page_test.dart failed
  on the missing parser. Retest with --coverage passed four tests with
  53/53 lines hit. Reviewed malformed inputs, mixed permissions, extra
  fields, duplicate IDs, cursor limits and the diff.
- In a disposable test with 50 synthetic products, Django generated
  179728-byte owner and 176878-byte attendant pages using long Unicode
  labels. dart probe.dart and dart compile js with Node both decoded
  the real response bodies and preserved 9007199254740991 cents and
  owner reorder thousandths. The 256 KiB cap includes both full pages.
  No browser UI, camera or physical phone test.
- Clean staged make check passed with 111 Flutter tests, web build,
  analyzer, 31 server tests and 249 subtests, lint, type, deployment
  and security checks. Isolated PostgreSQL 17.12 migrate, drift check,
  59 account tests and 66 restricted tests passed. No schema changes.
  Recheck docs, whitespace and Gitleaks. Daybreak credits exhausted.
- Next verify outstanding hosted jobs and connect the product reader
  to authenticated browser and Android sessions. Test bounded replies,
  redirection, locked access and responses arriving after logout.

## 2026-12-28 · T5 authenticated product reads

- Verified both hosted jobs for 2e28475, 3357479 and 1f468e5. Matched
  main tree 22e352c before editing. Daybreak reported exhausted credits.
- Require scoped reads with separate browser and Android credentials.
  flutter test --no-pub test/product_read_test.dart test/android_session_test.dart
  failed on missing product reads. Rerun with --coverage and
  test/shop_page_test.dart passed 33 tests. flutter analyze passed.
  Reviewed the diff for URL encoding, redirects, byte limits, rejected
  input, late replies on close and Android lock during credential lookup.
- PostgreSQL 17.12 migrate and makemigrations --check passed in isolation.
  59 account and 66 restricted database tests passed. No schema change.
  Clean staged make check passed including 119 Flutter tests, web build,
  31 server tests with 249 subtests, formatting, typing, deployment checks
  and configured scanners. Recheck docs, whitespace and secrets after log.
- No live services or device run. Next connect the shop directory to the
  bilingual product list and test navigation, search, paging and lock.

## 2026-12-28 · T5 bilingual catalog browsing

- Verified main 4da4e6d. Hosted run 52179698762 in progress.
  Open the selected shop, show localized names and exact KES prices,
  search by name or typed barcode and page with the submitted filters.
- flutter test --no-pub test/browser_login_test.dart test/android_login_test.dart
  first failed four navigation cases. Extra regressions exposed stale shop
  names on denial and a second tap replacing the pending state. After fixes
  the same tests with --coverage passed all 35. flutter analyze passed.
  Reviewed the diff, 320 × 568 tests, language switching, retry, lock,
  browser resume and dismissal after 401, 403 and 404.
- Clean staged make check passed with 126 Flutter tests and web build,
  31 server tests and 249 subtests, deployment checks, lint, typing and
  configured security scans. Recheck docs, whitespace and secrets.
  No schema change. Swahili needs fluent review. No physical device,
  browser interaction or camera test. Daybreak still unavailable.
- Next expose owner-only archived searches even when the active list
  is empty. Verify server-side permission and hide controls on ambiguity.

## 2026-12-28 · T5 owner archive browsing

- Verified main 0a38249. Hosted run 52179698762 check passed, Android
  pending. Run 52180083282 pending. Preserve the existing JSON contract.
  Show archive filters to owners even without active products. Keep all
  changes and archive reads protected by current server permissions.
- Isolated PostgreSQL 17.12 runtime suite first failed the missing
  management header. Recheck passed all 67 tests, including owner,
  attendant, other shop and error cases. Migrate, makemigrations --check
  and 59 account tests passed. No schema changes.
- flutter test --no-pub test/browser_login_test.dart first failed both
  languages. Fixed case-insensitive hint lookup. Rerun with --coverage
  and test/android_login_test.dart passed 38 tests. Reviewed the diff,
  filter retention, no-store and missing or contradictory hints.
- Clean staged make check passed with 129 Flutter tests, web build, 31
  server tests and 249 subtests, typing, lint, deploy and security checks.
  Recheck docs, whitespace and secrets. No real device or fluent review.
  Daybreak credits exhausted.
- Next verify client product writes with exact decimal inputs, immutable
  request IDs, CSRF, PIN interruption and strict reply matching.

## 2026-12-28 · T5 authenticated product writes

- Verified main 79c63e3. Both jobs passed on 52179698762. Check passed
  on 52180083282 with Android pending. Run 52180373342 pending.
- Require exact cents and thousandths, a stable UUID per request and
  confirmation of the matching product and version. flutter test --no-pub
  on product_write_test.dart and android_session_test.dart failed before
  implementation. Retested with --coverage together with android_auth_api_test.dart
  and browser_auth_api_test.dart. All 46 passed, including 49/49 lines in
  product_write.dart. flutter analyze passed.
- Reviewed diff for CSRF, cookie and bearer separation, untrusted responses,
  conflicts, lock during CSRF bootstrap and reuse of the immutable request.
  No automatic write retries. The existing UUID package supplies IDs.
  Clean staged make check passed 138 Flutter tests and the web build,
  31 server tests with 249 subtests, typing, lint, deployment and scans.
  Recheck docs, whitespace and secrets. No schema change or live writes.
- Next connect add, edit and archive forms to authenticated sessions.
  Confirm before archive, preserve uncertain submissions for explicit retry
  and reload after conflicts. Durable offline delivery belongs to T10.

## 2026-12-28 · T5 owner add, edit and archive forms

- Repeated main read confirmed ba0d0a7 after initial stale response.
  Hosted runs 52179698762 and 52180083282 passed both jobs. Check passed
  for 52180373342, Android pending. Run 52180671904 pending.
- Require explicit confirmation for archive, exact input, single submission,
  same-key manual retry and removal of restricted data. flutter test
  --no-pub test/product_editor_test.dart failed on missing write support.
  A denial test timed out because the test parent kept displaying a busy
  editor. Model actual dismissal and assert fields are gone. Added real
  login widget paths for role loss on save and background PIN lock.
- Retest with --coverage and browser_login_test.dart plus
  android_login_test.dart passed 47 tests, 120/120 lines in the editor.
  Reviewed diff, access checks, labels, 320 × 568 layout, conflict and
  uncertain outcomes. flutter analyze and clean staged make check passed
  with 147 Flutter tests, web build, 31 server tests and 249 subtests,
  lint, typing, deploy and scans. Recheck docs, whitespace and secrets.
- No device or fluent language review. Drafts and pending retries remain
  in memory only until dismissal or lock. No new schema. Next implement
  bounded CSV parsing, line errors and formula handling. Upload, preview
  confirmation, photos and camera scanning remain open within T5.

## 2026-12-28 · T5 CSV preview parsing and spreadsheet output

- Main 71e7273 confirmed. Both jobs passed on 52180373342. Check
  passed on 52180671904, Android pending. Run 52181034910 pending.
- Require bounded UTF-8 input, exact prices and quantities, row numbers,
  duplicate errors and formula handling. Reviewed Python CSV and OWASP
  guidance. Recorded working file, row and formatting limits in the
  catalog decision. No upload endpoint in this step.
- python -m pytest -q tests/test_product_csv.py failed on the missing
  module. Reran with tests/test_product_input.py after sharing product
  validators and fixing Ruff C408. 8 tests and 75 subtests passed.
  Reviewed diff including BOM, malformed UTF-8, quoted lines, invalid
  numbers, duplicate codes, full-width formulas and escaping.
- PostgreSQL 17.12 migrate, makemigrations --check, 59 account tests and
  67 restricted tests passed. Clean staged make check passed with 36
  server tests, 273 subtests, 147 Flutter tests, web build, lint, typing,
  deployment and scanners. Recheck docs, whitespace and secrets.
  No spreadsheet application test. Daybreak credits exhausted.
- Next add owner-only, rate-limited CSV preview with a matrix entry,
  shop-scoped barcode checks including archives and zero catalog writes.

## 2026-12-28 · T5 owner CSV preview endpoint

- Verified main 77d913e. Both jobs passed on 52180671904. Check passed
  for 52181034910 with Android pending. Run 52181315036 pending.
- Require authenticated owner scope, CSRF, throttling and no catalog
  writes. Isolated runtime tests first had an annotation error, then
  failed on missing route and quota. python -m pytest -q
  tests/test_permission_matrix.py failed on the missing view. Corrected
  import order, optional media parameters and isolated the test clock
  past the login budget consumed by earlier tests. Retest passed 4 tests
  and 166 subtests. Reviewed the diff for valid file type, byte and row
  limits, denial, account-wide throttling and archived barcode checks.
- PostgreSQL 17.12 migration and drift checks passed with 59 account and
  70 restricted tests. Clean staged make check passed 36 server tests
  and 283 subtests, 147 Flutter tests, web build, lint, typing, deployment
  and scanners. Recheck docs, whitespace and secrets. No external uploads.
- Next add atomic owner confirmation with per-row UUIDs. Test conflicts
  on a later product, rollback including events and replay without duplicates.
  Client file selection and preview, product photos and scanning still open.

## 2026-12-28 · T5 atomic CSV confirmation

- Verified main 9463cd1. Both jobs passed on 52180671904. Check passed
  on 52181034910, Android pending. Runs 52181315036 and 52181608646 pending.
- Require owner and CSRF checks, valid input, one UUID per row and full
  rollback on conflict. Restricted runtime tests failed on missing route.
  python -m pytest -q tests/test_permission_matrix.py failed on missing
  view, then passed 4 tests with 176 subtests. Fixed Ruff TRY004.
  Reviewed diff for duplicate fields, file limits, transaction boundaries,
  versioned creation digests, scope and rollback including audit records.
- PostgreSQL 17.12 migrate and makemigrations --check passed with 59
  account and 73 restricted tests. In an extra disposable Django client
  run with 200 synthetic rows, two simultaneous identical confirmations
  both returned 201 with the same ordered IDs. Exactly 200 products and
  events resulted, other shop codes remained available and request 21
  returned 429. Preview was 323104 bytes. Allow 512 KiB for client replies.
- Clean staged make check passed 36 server tests and 293 subtests,
  147 Flutter tests, web build, lint, typing, deploy and security checks.
  Recheck docs, whitespace and secrets. Separate dart write_probe.dart
  and dart compile js plus Node each passed 1200 price and level round
  trips near zero and the exact maximum. Daybreak still unavailable.
- Next implement strict Flutter CSV preview and confirmation decoding,
  then wire authenticated requests and file selection. No end-to-end UI yet.

## 2026-12-28 · T5 Flutter CSV preview and confirmation data

- Verified main c7ff37a and read back all eight preceding commits in this
  run. Both hosted jobs passed through 77d913e. Check passed on 52181608646
  with Android pending. Run 52181916698 pending.
- Require bounded, typed rows, fail closed on row errors, preserve the
  reviewed file and reuse one ordered set of UUIDs on retry. flutter test
  --no-pub test/product_import_test.dart failed on the missing decoder.
  An extra regression exposed loss of the initial UTF-8 BOM. Fixed it
  and reran with test/product_page_test.dart. All eight passed.
- Reviewed diff for payload limits, invalid fields, duplicate barcodes,
  unknown error codes and mismatched confirmation replies. In a disposable
  restricted PostgreSQL database, Django preview returned 323104 bytes
  for a 200-row synthetic file. dart import_probe.dart preserved the
  original bytes including BOM and produced a 114288-byte request. Two
  simultaneous confirmations yielded 200 products and 200 events total.
  dart compile js web_import_probe.dart plus Node verified 200 distinct
  stable UUIDs and matched the reply. No live external services.
- Clean staged make check passed with 151 Flutter tests, web build, 36
  server tests, 293 subtests, typing, lint, deploy and configured scanners.
  Recheck docs, whitespace and secrets. Last schema unchanged, 59 account
  and 73 restricted tests passed for c7ff37a. Daybreak credits exhausted.
- Next recheck hosted jobs then test authenticated Flutter CSV preview
  and confirmation requests on Android and web. Bound responses, retain
  IDs across uncertain retries and check lock/close during upload. Add
  file selection and bilingual review UI before moving on to photos and
  camera scanning. No physical device or fluent Swahili review yet.

## 2026-12-28 · T5 authenticated Flutter CSV requests

- Reconciled main eb48ba1 with tree 4871d30. Both hosted jobs passed on
  52181608646, 52181916698 and 52182212489. Daybreak usage returned
  credits_exhausted. No scan started.
- Require scoped preview and explicit same-shop confirmation, immutable
  input, stable IDs on manual retry, bounded responses and Android lock
  checks. flutter test --no-pub test/catalog_imports_test.dart
  test/android_session_test.dart failed on missing imports support.
  Retest with --coverage and product_write, android_auth_api and
  browser_auth_api tests passed 55 tests. flutter analyze passed.
- Reviewed diff for CSRF, separate credentials, rejection of redirects,
  stale replies, row errors and mismatched IDs. Full staged make check
  passed 160 Flutter tests, web build, 36 server tests with 293 subtests,
  strict typing, lint, deploy and configured scans. Recheck docs, diff
  and secrets. No schema changes. Mock HTTP only, no live uploads.
- Next implement bounded local selection on both platforms. Preserve the
  Android PIN lock on document picker return, then add the bilingual
  review and confirmation UI. Photos and camera scanning remain open.

## 2026-12-28 · T5 bounded CSV file selection

- Verified main cf042dd, hosted 52215117920 pending. Require explicit
  file selection, cancellation and a 128 KiB cap. Reviewed Android
  ACTION_OPEN_DOCUMENT and EXTRA_LOCAL_ONLY, MDN file input cancellation
  and Dart JS interop docs. Use platform APIs with no new packages,
  storage permission or persistent URI grants.
- flutter test --no-pub test/csv_picker_test.dart failed before picker
  support. Three tests passed with mocked platform messages. Removed
  redundant imports flagged by flutter analyze, then reran both cleanly.
  dart compile js and a Node input simulation verified success, cancel
  and rejection before reading an oversized file. Corrected the simulation
  to supply document.currentScript and checked explicit completion.
- Reviewed diff for capped reads off the main Android thread, UTF-8,
  NULs and suppressed provider details. Clean staged make check passed
  163 Flutter tests, web build, 36 server tests with 293 subtests,
  lint, typing, deploy and scanners. Recheck docs, whitespace and secrets.
  Native compilation awaits hosted CI. No real picker or device run.
- Next test the bilingual CSV review panel, denial and stable retries,
  then connect selection to each authenticated shop without bypassing
  the PIN on return. No schema changes.

## 2026-12-28 · T5 review CSV before saving

- Main 8ffbcd1. Require explicit preview, exact prices and quantities,
  blocking row errors and retry with unchanged IDs. Hosted check passed
  on cf042dd, Android pending. Both jobs pending on 8ffbcd1.
- flutter test --no-pub test/csv_panel_test.dart failed on missing
  draft and panel. With --coverage and test/csv_picker_test.dart all
  10 passed. flutter analyze passed. Reviewed disposal, denial, conflict,
  delayed selection, and both languages at 320 by 568. Swahili needs-review.
- Clean staged make check passed 170 Flutter tests, web compilation,
  36 server tests with 293 subtests, lint, typing, deploy and security
  checks. Recheck docs, whitespace and secrets after this entry.
  No schema changes. No physical picker test.
- Next connect the panel to the signed-in owner catalog and test
  fresh authorization and Android PIN lock on return.

## 2026-12-28 · T5 owner catalog import on web and Android

- Main c70f93a. Hosted Android and check passed on cf042dd. Hosted
  check passed for 8ffbcd1, Android still pending. Both jobs in flight
  for c70f93a. Require a new owner response after resuming and no
  upload until the shopkeeper explicitly previews and confirms.
- flutter test --no-pub test/browser_login_test.dart test/android_login_test.dart
  failed both new access tests before wiring. With --coverage plus
  test/csv_panel_test.dart and test/product_editor_test.dart, 56 passed,
  then 57 passed with additional shop and device isolation coverage.
  flutter analyze clean. Reviewed lifecycle, role downgrade, logout and
  stale callbacks. One volatile draft per session, documented in catalog.md.
- Clean staged make check passed 173 Flutter tests, web build, 36 server
  tests and 293 subtests, lint, typing, deploy and scanners. Recheck
  docs, whitespace and secrets. Mocked selection and HTTP only. Native
  and real browser selection, fluent Swahili review and hosted CI remain
  to verify. No schema change.
- Next test bounded decoding and metadata removal for product photos,
  then private shop storage and authorized access. Camera scanning remains.

## 2026-12-28 · T5 bounded product photo decoding

- Main ac1b286. Hosted check and Android passed for 8ffbcd1 and
  c70f93a. Both pending for ac1b286. Daybreak reported exhausted
  credits, so no scan. Require strict, bounded JPEG decoding, metadata
  removal and rejection of malformed data without provider calls.
- Reviewed published versions, maintenance, licenses, API and Python
  process limits. Pinned simplejpeg 1.10.1 and NumPy 2.5.5 using uv add
  --no-build. No other package changed. See catalog.md for limits.
- uv run --locked python -m pytest -q tests/test_product_photo.py
  failed first on missing module, then on worker startup error leakage.
  After handling failure, seven tests and four subtests passed. Rebuilt
  copied virtualenv for correct mypy interpreter, fixed Ruff import order.
  Reviewed worker environment, timeout cleanup, strict header and pixel
  limits, fresh encoding and type stub. Process limits provide no OS jail.
- Clean staged make check passed 43 server tests and 297 subtests,
  101 mypy files, OSV on 48 server lock entries, pip-audit, Bandit,
  Semgrep, deploy, lint, 173 Flutter tests and web build. Recheck docs,
  whitespace and secrets. No migrations or reachable upload yet.
- Verified signed Debian packages for temporary PostgreSQL 17.12.
  Unix sockets unavailable. An isolated loopback cluster passed seven
  catalog.change_checks tests. Next implement private photo storage with
  owner writes, versioning, idempotency, RLS and audit. Then signed
  access, client integration and barcode scanning.

## 2026-12-28 · T5 private versioned photo storage

- Main 771bea1. Hosted check and Android passed on ac1b286. Both jobs
  pending on 771bea1. Require an owner, fresh product version, private
  storage and exactly one event on concurrent retries.
- Restricted catalog.photo_checks first failed on missing ProductPhoto,
  then failed replay when the decoder was unavailable. Look up identical
  receipts before decoding and again after locking. Reviewed trigger
  privileges, stale writes, audit rollback, archived and foreign visibility,
  clearing of replaced bytes and transaction boundaries. Reused EDITED.
- Fixed generated migration style, binary field typing and test package
  discovery. Isolated PostgreSQL 17.12 manage.py migrate and makemigrations
  --check --dry-run passed from empty and over 771bea1. All 18 focused
  photo and scope tests passed on both. manage.py test accounts passed
  59 tests. Full restricted suite including new CI checks passed 78.
- Clean staged make check passed 43 server tests and 297 subtests, 105
  typed files, 173 Flutter tests, web build, lint, deploy and scanners.
  Recheck docs, whitespace and secrets. PostgreSQL 19 still needs hosted CI.
- Next expose owner JPEG upload and authenticated signed reads. Test
  permission matrix, expiry, CSRF, replacement and upload budget. No client
  photo support or camera scanning yet.

## 2026-12-28 · T5 private product photo API

- Main 530f225. Hosted check passed on 771bea1 with Android pending.
  Both jobs pending on 530f225. Require bounded owner uploads and
  authenticated signed reads with expiry and fresh membership checks.
- Restricted catalog.photo_http_checks failed twice on the missing
  route. A cookie and CSRF test then exposed a missing frame-ancestors
  directive in the photo response. Removed the custom CSP override.
  All three passed. Reviewed Django signing docs, 60 second expiry,
  per-account and product binding, replacement, denial, revocation,
  cache controls and shared throttling. Updated API and R07.
- Isolated PostgreSQL 17.12 migrations and drift checks passed. Passed
  59 account and 81 restricted tests. Permission matrix passed 4 tests
  and 186 subtests. Clean staged make check passed 43 server tests
  with 307 subtests, 108 typed files, 173 Flutter tests, web build,
  deploy, lint and security checks. Recheck docs, whitespace and secrets.
- No schema change. Hosted CI pending. Ingress limits and log exclusions
  still need operational verification. Next validate signed reads from
  Flutter, then implement owner selection, upload, display and scanning.

## 2026-12-28 · T5 authenticated Flutter photo reads

- Main ab545fb. Require two bounded GETs with the same shop, product and
  origin and a session check between them. Reject redirects and rebuild the
  path locally. Do not persist signed links.
- flutter test --no-pub test/product_photo_test.dart failed on missing
  ProductPhoto. With --coverage plus imports and Android and web API
  tests 34 passed. Removed an unnecessary import flagged by the analyzer.
  Added page suites and reran. All 46 passed with flutter analyze clean.
- In disposable PostgreSQL 17.12 generated a synthetic product image and
  used the Django endpoint with a test session. Replayed its actual
  205-byte JSON and 678-byte JPEG through MockClient in a temporary
  flutter test contract_probe_test.dart. Reconstructed URL and bytes
  matched. No live network test. Additional local decoder samples passed
  portrait and landscape at the pixel ceiling, grayscale and 1 by 1.
  Review visual quality of stride reduction on real photos before pilot.
- Reviewed credential confinement, late replies, limits and unchanged
  JSON default. Clean staged make check passed 181 Flutter tests, web
  build, 43 server tests with 307 subtests, 108 typed files, deploy,
  lint and scanners. Recheck docs, whitespace and secrets. No new schema.
  Daybreak usage still returned credits_exhausted. Hosted CI pending.
- Both hosted jobs passed on 771bea1. Next reconcile 530f225, ab545fb and this commit.
  Test owner JPEG upload with stable request ID and version across retries,
  then implement photo selection, orientation, private display and camera
  barcode scanning. T5 remains open. Physical picker and fluent Swahili
  checks remain unverified.

## 2026-12-28 · T5 authenticated photo uploads in Flutter

- Read AGENTS.md, task.md and progress. Matched main db8465f and
  snapshot e362801. Both hosted jobs succeeded on runs 52217410994,
  52217780074 and 52218058802. Daybreak reported credits_exhausted.
- Require same product, version, UUID and JPEG on explicit retry,
  bounded receipts, CSRF and lock checks on both transports.
  flutter test --no-pub test/photo_write_test.dart failed on missing
  PhotoWrite. With --coverage plus catalog_imports, product_photo and
  both auth API suites, 40 passed. flutter analyze passed.
- Reviewed credential and media headers, invalid paths, lock after
  bootstrap, immutable bytes, duplicate submission and ambiguous replies.
  Clean staged make check passed 187 Flutter tests, web build, 43 server
  tests with 307 subtests, 108 typed files, lint, deploy and scanners.
  Recheck docs, whitespace and secrets with this entry. No schema change.
- Next implement bounded local JPEG selection, orientation and metadata
  removal. Then add private display, owner confirmation and scanning.
  Mock transport only. Hosted CI pending.

## 2026-12-28 · T5 local photo selection

- Main 2845496. Hosted run 52302464619 pending. Require local,
  cancellable JPEG selection with bounds, orientation and fresh encoding.
  Reviewed Android and browser docs and recorded limits in catalog.md.
- flutter test --no-pub test/photo_picker_test.dart failed on missing
  picker and bounds checks. With --coverage, csv_picker and photo_write,
  12 passed twice. flutter analyze passed. Added a generated red and blue
  JPEG and an Android emulator integration test to the hosted job.
- dart compile js and a temporary isolated Chromium test verified EXIF
  rotation, comment and EXIF removal, CSV selection and cancellation.
  Verified signed Debian packages. Added chromium-common for ICU and
  waited for an explicit loopback completion instead of an early DOM dump.
  Simulated file selection only. Native processing awaits hosted Android.
- Reviewed bounded stream reads, bitmap disposal, metadata and no new
  permissions. Clean staged make check passed 190 Flutter tests, web,
  43 server tests and 307 subtests, lint, types, deploy and scanners.
  Recheck docs, whitespace and secrets. No migrations.
- Next test owner review and explicit save, attendant display, uncertain
  replies and disposal. Then connect to the signed-in catalog.

## 2026-12-28 · T5 bilingual photo review

- Main ea9e926. Check passed on 2845496, Android pending. Both hosted
  jobs pending on ea9e926. Require on-demand private display, local
  preview, explicit owner confirmation and recovery on uncertain writes.
- flutter test --no-pub test/photo_panel_test.dart failed on missing
  panel and workspace. A subsequent regression test caught the previous
  upload staying enabled after an invalid replacement. Clear that request
  on error. With --coverage plus picker and upload tests all 17 passed.
  flutter analyze clean. Both locales at 320 by 480. Swahili needs-review.
- Reviewed session and shop binding, image cache eviction, failure and
  retry controls, denial and late selection. Clean staged make check
  passed 198 Flutter tests, web build, 43 server tests and 307 subtests,
  types, lint, deploy and scanners. Recheck docs, whitespace and secrets.
  No schema change. No human or actual camera verification.
- Next connect the panel to each signed-in catalog. Test owner downgrade
  and return from Android picker through the existing PIN gate.

## 2026-12-28 · T5 photos in authenticated catalogs

- Main 22ffc82. Hosted run 52302464619 passed both jobs. Check passed
  on 52302991788, Android pending. Hosted 52303526296 pending.
- Require on-demand access, Android relock before preview, no automatic
  uploads and role checks on resume. flutter test --no-pub with
  test/android_login_test.dart and test/browser_login_test.dart failed
  both new scenarios before integration. With --coverage plus photo
  panel, product editor and CSV panel all 67 passed. Analyzer clean.
- Reviewed directory and session wiring, shop binding, logout, role
  loss, versioned confirmation and active product controls. Clean
  staged make check passed 200 Flutter tests, web build, 43 server
  tests with 307 subtests, lint, typing, deployment and scanners.
  Recheck docs, whitespace and secrets. No migration. Mock picker and
  HTTP here. Real picker, physical devices and human language review
  unverified. Recheck hosted native orientation test.
- Next test local retail barcode decoding, camera access, scan review
  and manual fallback for both product lookup and entry.

## 2026-12-28 · T5 · Read retail symbols locally

- Accept aligned EAN-8 and EAN-13 symbols in either direction from
  padded luminance or RGBA frames. Reject inconsistent guards, parity,
  contrast and check digits. Reviewed against GS1 26.0, pp. 324–326.
- flutter test --no-pub test/ean_reader_test.dart failed on missing
  reader. With --coverage all three tests passed. Flutter analyze clean.
  Reviewed diff, frame bounds, leading zeros and two-line agreement.
  Clean staged make check passed 203 Flutter tests, web build, 43 server
  tests with 307 subtests, typing, lint, deploy checks and scanners.
  No migrations. Synthetic patterns only. Real cameras unverified.
- Hosted check and Android passed for 2845496 and ea9e926, including
  the native photo test on the latter. Hosted check passed for 22ffc82.
  Recheck its Android job and both jobs on 741ddfd.
- Next test explicit camera capture, stop before confirming a code,
  manual fallback and background/disposal safety, then wire both forms.

## 2026-12-28 · T5 · Camera capture and explicit review

- Accept only an intentional scan session. Stop on read, timeout,
  background or disposal. Show digits for review and keep manual entry.
  flutter test --no-pub test/scan_panel_test.dart failed on missing
  camera and panel. With --coverage plus ean_reader all nine passed.
  Analyzer clean. Swahili needs review.
- Reviewed camera 0.12.2 and seven locked dependencies on pub.dev and
  in source, including BSD licences, dates, formats and permission
  handling. Offline resolution required cross_file 0.3.5+5. The old
  archive check rejected numeric build suffixes. bash tools/fetch-pub.sh
  verified all 20 files in a fresh cache. Five malformed names rejected.
  Removed library microphone and write-storage requests using Android
  manifest merge rules. No audio capture, file writes or uploads here.
- Clean staged make check passed 209 Flutter tests, web build, 43
  server tests and 307 subtests, lint, typing, deployment and scanners.
  Reviewed diff, locks, lifecycle and Android registration. No migration.
  Separately built a temporary Flutter web target using DeviceCamera
  with --no-web-resources-cdn. In isolated Chromium, python3 scan.py
  supplied a synthetic 640×480 canvas stream through mediaDevices.
  Correct EAN-13, no audio request and all tracks ended on stop.
  No real devices or permission prompts verified.
- Hosted Android passed on 22ffc82 and check passed on 741ddfd.
  Next integrate explicit review into product lookup and editor,
  then check Android permissions and hosted results.

## 2026-12-28 · T5 · Product lookup and entry with camera review

- Reconciled main at e94c3c2 and recovered the staged integration.
  Use a reviewed code in exact search or an owner's add/edit draft.
  Preserve typed values on cancel and require separate Search or Save.
- flutter test --no-pub test/product_scan_test.dart failed before
  integration on missing createCamera. The first combined invocation
  named a missing product_browser_test.dart. Corrected to product_read
  with product_scan, product_editor and scan_panel. All 23 passed with
  --coverage and analyzer clean. Full Flutter coverage run passed 213
  tests. LCOV recorded 2222/2311 lines excluding generated paths.
- Reviewed controls, scope, archive and pending writes. Clean staged
  make check passed 213 Flutter tests, web build, 43 Python tests with
  307 subtests, lint, types, deployment checks and security scanners.
  No migrations. Simulated cameras only. No physical device or human
  language review. Daybreak reported credits_exhausted, no paid scan.
- GitHub job 161757701495 failed to start Dart Development Service
  before restart verification on 741ddfd. Both jobs passed on c3f9860.
  Check passed on e94c3c2 but Android job 161761894797 stopped on
  Maven HTTP 429 fetching Kotlin, before tests. Recheck on this push.
- Next verify the merged APK's camera permissions and optional
  hardware, then reconcile the hosted service and emulator suites.

## 2026-12-28 · T5 · Verify Android camera permissions

- Reject microphone, media, broad storage and SMS permissions. Require
  optional camera hardware. Check the actual merged debug APK using
  Android SDK apkanalyzer manifest print after the emulator tests.
  Added R15 to the threat model. No release APK built or inspected.
- python3 tools/test_camera_manifest.py failed before the checker
  existed and again for READ_MEDIA_AUDIO in two tag variants. All
  three tests passed after correction. Ruff check and format --check
  on both Python files and bash -n tools/test-android.sh passed.
  First make check rejected a fragment link. Linked the decision file
  directly and reran clean staged make check successfully (15 threats,
  213 Flutter tests, web build, 43 Python tests with 307 subtests,
  lint, types, deploy checks and all mandatory scans). Reviewed diff.
- Built PostgreSQL 19.0 from the upstream checksum-verified archive
  in scratch. A local Unix socket was unavailable, so used loopback
  inside a network namespace with disposable SCRAM credentials. Ran
  manage.py makemigrations --check --dry-run (no changes), manage.py
  test accounts (59 passed), migrate --noinput and the restricted
  shop_app suite from tools/check_services.sh (81 passed). A second
  disposable cluster upgraded catalog 0003 to 0004 with an existing
  product. Replaying its creation kept the same version, barcode zeros,
  price, reorder quantity and one audit event. No Docker or Redis here.
- Next check hosted jobs on 4ccad0e and this step, including merged
  permissions and process restart. Close T5 only after that evidence.

## 2026-12-28 · T5 · Ignore frames with competing labels

- A valid code must appear on two sampled lines with no second valid
  code detected anywhere on those lines or the other sampled lines.
  flutter test --no-pub test/ean_reader_test.dart initially returned
  the first label when two were visible. Reproduced early selection
  in isolated Chromium using a temporary Flutter target and a 640×480
  canvas video stream showing two stacked labels before switching to
  one. After the change, python3 mixed.py observed the expected EAN-13
  only after the change to one label, no audio and closed video tracks.
  These are synthetic frames. Unsampled labels can still be missed.
- Reviewed the reader, per-line deduplication, tests and decision.
  flutter test --no-pub with ean_reader, scan_panel and product_scan
  passed all 14. Analyzer clean. Clean staged make check passed 214
  Flutter tests, web build, three manifest tests, 43 Python tests with
  307 subtests, lint, type, deploy and security checks. No migrations.
- Measured the unchanged server with scratch-only Apache-2.0 coverage
  7.18.1 from a hash-verified wheel. coverage run -a with pytest, the
  account tests and restricted role suite passed. coverage report
  measured 1545/1596 statements (97%) across accounts, audit, catalog,
  config and shops excluding tests and migrations. shops/permissions.py
  hit 20/20. The separately isolated JPEG worker counts as uncovered
  even though its input/output tests ran.
- Scratch dart probe_upc.dart exercised 17 module widths and ten
  subpixel offsets for a synthetic UPC-A. Correct zero-prefixed digits
  in 168/170. Two misses at 2.4 pixels per module, no incorrect result.
  Reposition the label or type the code. No physical recognition claim.
- Hosted check passed on 4ccad0e. Next verify both Android jobs and
  fb04545's service checks plus this revision before closing T5.

## 2026-12-28 · T5 · Android integration launch reliability

- Both hosted jobs passed for 4ccad0e, including the process restart.
  fb04545 passed the service job, but Android job 161936645875 failed
  during Dart Development Service startup before the photo test ran.
  This prevented the later APK manifest check. Reviewed Flutter 3.50.4
  integration_test_device.dart and base/dds.dart for startup ordering.
- python3 tools/test_android_runner.py initially failed both retry
  scenarios. After implementation, three simulated runner tests passed
  including a second failure, installed app, partial run and assertion.
  Corrected lint and shell quoting. Ruff check, format and bash -n
  tools/test-android.sh passed. Reviewed the diff and temporary log
  cleanup. Never clear app data to retry. One retry only for the exact
  pre-test failure and zero passed on an empty disposable emulator.
  Both restart stages must run again if verification failed to launch.
- Clean staged make check passed both sets of tooling tests, 214
  Flutter tests, web build, 43 Python tests with 307 subtests, lint,
  types, deployment checks and security scans. No migration changes.
  No claim of a retry observed on a real runner.
- Hosted service job passed on ea26c3e. Next reconcile its Android
  result and both jobs on this runner change, verify the APK permission
  check in the logs, then close T5 and begin T6 if green.

## 2026-12-28 · T5 · Remove implicit storage read access

- Job 161938782787 on ea26c3e passed the four vault tests, JPEG
  integration and both restart stages, then rejected a forbidden
  permission in the merged debug APK. The old error did not identify
  which permission. Keep the build blocked on any forbidden match.
- Inspected camera_android_camerax 0.7.6+5, which requests legacy
  WRITE_EXTERNAL_STORAGE. Reviewed Android's manifest merge documentation
  and com.android.tools.build:manifest-merger:32.3.1 XmlDocument.java.
  A lower-target library requesting write access can cause an implicit
  READ_EXTERNAL_STORAGE request. Explicitly remove both. Treat this as
  a candidate cause pending a rebuilt APK. Report only the matching
  fixed permission names if any remain.
- python3 tools/test_camera_manifest.py failed on missing removal and
  missing diagnostic names (19 failures). All four tests now pass and
  python3 tools/test_android_runner.py passed all three. Ruff check
  and formatting passed. Reviewed diff and reran clean staged make check
  successfully including deployment checks, scanners, type checks,
  43 Python tests and 307 subtests, 214 Flutter tests and web build.
  No migration changes.
- Next verify this commit's hosted services, integration suite and the
  final apkanalyzer result. If blocked, inspect the exact names before
  changing any more manifest entries. No release or device claims.

## 2026-12-29 · T5 verified and T6 receipt valuation

- Reconciled main at 5aee0d4 after scratch maintenance and restored
  the uncommitted T6 step from the prior session. Hosted run 52359031623
  passed both jobs including seven Android tests, merged APK permission
  checks and restricted database checks. T5 acceptance tests passed.
  Real devices, picker prompts and human Swahili review remain unverified.
- T6 covers exact weighted receipt values, shortfall reconciliation,
  unknown cost and snapshot restoration in isolation. Repeated
  python -m pytest -q tests/test_valuation.py before implementation
  (missing purchases), then six tests plus three subtests passed.
  Prior Bandit B101 findings resolved with unittest assertions.
  A separate seeded comparison against Decimal half-up at precision
  80 passed 20,000 receipt, allocation and reversal cases.
- Reviewed bounds and snapshot limits. Clean staged make check passed
  49 Python tests with 310 subtests, 214 Flutter tests, web build,
  typing, lint, deploy and mandatory security scans. Daybreak returned
  credits_exhausted. No paid scan. No schema or API in this step.
  Balance equality alone cannot authorize a reversal. Next verify
  scoped suppliers, then transactional receiving and movement identity.

## 2026-12-29 · T6 · Supplier creation and access

- Verified 30d0127 on main. Require owner creation, scoped member
  reads, atomic audit and a single supplier even on concurrent retries.
  Permission and service tests first failed on the missing action/model.
  Reviewed forced RLS, grants and trigger. No supplier edits, deletes
  or access to costs. See decisions/purchases.md.
- Clean staged make check passed (49 tests, 311 subtests, 214 Flutter
  tests, web build, typing, lint, deploy checks and required scanners).
  Disposable PostgreSQL 19 with SCRAM on isolated loopback passed
  manage.py makemigrations --check --dry-run, test accounts (59),
  migrate and the restricted unittest suite (85). Upgraded a populated
  audit 0007/catalog 0004 database, replayed a product and checked its
  version, price, quantity threshold, barcode and single audit event.
  All 17 supplier and role checks passed after upgrade.
- Scratch coverage run over pytest and restricted tests measured 99%
  for purchases and shops/permissions.py together, excluding migrations
  and check modules. Hosted jobs pending. No receiving or HTTP access
  yet. Next test scoped supplier GET pagination and owner POST.

## 2026-12-29 · T6 · Supplier selection and creation API

- Verified c54f74a on main. Four restricted-role HTTP tests failed at
  the missing route. Added GET and POST to the endpoint matrix and
  exercised both login paths, role denial, foreign shops, revoked
  credentials, replay, validation and scoped pagination with 51 equal
  names. Reviewed the projection for cost and actor disclosure.
- Bandit flagged the empty token default in the test helper (B107).
  Changed the optional parameter to None. Clean staged make check
  passed (49 tests, 321 subtests, 214 Flutter tests, web, deploy,
  formatting, typing and required scanners). Isolated PostgreSQL
  migrate plus restricted unittest suite passed 89 tests. Scratch
  coverage report measured 99% across purchases and shops/permissions.py
  excluding migrations and check modules. No schema change.
- Hosted check passed for 30d0127 and c54f74a. In run 52446743737
  Android passed four tests then adb reported offline at photo test
  DDS startup. Requested a retry of only that job. Android pending.
  No release. Next validate owner-priced purchase lines and prevent
  any partial or cross-shop order before implementing receipt.

## 2026-12-29 · T6 · Owner-priced purchases

- Verified e9c70bc on main. First ran the permission test (missing
  MANAGE_PURCHASES) and loaded the restricted tests (missing Purchase).
  Added shop-scoped immutable orders, supplier and product validation,
  exact extended costs, server totals and atomic creation history.
  Reviewed the forced policies, deferred check and position constraints.
  An order alone cannot increase inventory or change cash.
- After correcting Ruff migration and context-manager findings,
  clean staged make check passed 49 tests with 322 subtests, 214
  Flutter tests, web build, deploy, lint, typing and mandatory scans.
  Disposable PostgreSQL manage.py makemigrations --check --dry-run,
  test accounts (59), migrate and restricted suite (96) passed. Tests
  include concurrency, direct write denial, incorrect total rollback
  and exact totals above the web integer limit. Scratch coverage report
  measured 99% for purchases plus shops/permissions.py, excluding
  migrations and check modules.
- Migrated populated purchases 0001 and audit 0008 to current, replayed
  product and supplier with one audit each and passed 24 post-upgrade
  checks. Hosted Android still pending. Next apply an order once under
  concurrent delivery, preserve stock snapshots and freeze posted units.
  Attendant assignment, endpoints and the client remain open.

## 2026-12-29 · T6 · Atomic owner receipt

- Verified f079221 on main. Added failing restricted tests before
  StockMovement existed. Implemented whole-order receipt, one immutable
  movement per line, scoped locking, snapshots, history and unit
  protection. The unit change test exposed PostgreSQL RestrictViolation.
  Mapped that named constraint to a conflict and verified ordinary
  product edits still pass. Reviewed RLS, grants and rollback.
- Clean staged make check passed 49 tests with 322 subtests, 214 Flutter
  tests, web build, lint, typing, deploy and required scans. Disposable
  PostgreSQL makemigrations --check --dry-run found no drift. Fresh
  migrate, test accounts (59) and restricted suite (102) passed.
  Scratch coverage report measured 99% over purchases and
  shops/permissions.py excluding migrations and check modules.
- Upgraded from populated purchases 0002 with an existing order and ran
  30 post-upgrade checks. A seeded 10-worker run sent 100 orders three
  times in shuffled order. Verified 100 contiguous movements, 100 receipt
  audits and final 85.400 units worth 561349 cents. No live data.
- Hosted run 52447125166 passed both jobs including Android and APK
  inspection. The earlier Android retry remains pending. Next test
  append-only reversal with original movement identity and exact value
  restoration. Still missing attendant assignment, adjustments, low
  stock, receipt endpoints and client work. Ledger follows in T7.

## 2026-12-29 · T6 · Append-only receipt reversal

- Verified d8df5f2 on main. Started with a missing StockReversal
  import, then tested owner-only reversal of the exact current movements.
  Reviewed the role matrix, history, unique links, inverse amounts,
  deferred completeness and rollback. The shared lock covers both
  receipt and reversal. Refuse stale lines even if balances match.
- Clean staged make check passed (49 tests, 322 subtests, 214 Flutter
  tests, web build, deploy, typing, lint and mandatory scans). Fresh
  PostgreSQL makemigrations --check --dry-run, migrate, test accounts
  (59) and restricted tests (107) passed. Scratch coverage report over
  purchases and shops/permissions.py excluding migrations and check
  modules measured 99%, including 97% on reversals.
- Seeded purchases 0003 using the previous checked server. Upgraded,
  replayed and reversed that same 1.250-unit, 1999-cent delivery.
  All 35 upgrade checks passed. In 30 isolated delivery/reversal races,
  23 reversals won and 7 stale attempts were rejected. Verified every
  adjacent balance, final quantity and cents. No production services.
- Hosted runs 52447125166, 52447726970 and 52448233046 passed both
  jobs. Check remaining CI including the 52446743737 Android retry,
  52448790314 and this commit. Daybreak credits remain unavailable.
  T6 stays open. Next write restricted-role tests for assigned,
  quantity-only attendant receiving. Deny other attendants, revoked
  members, mismatched quantities and any disclosure of costs. Then
  cover adjustments, low-stock lists, remaining endpoints and client.

## 2026-12-29 · T6 · Android verification recovery

- Restored main 0fafa31 after scratch cleanup. Confirmed hosted
  52448790314 passed both jobs. The older 52446743737 Android retry
  was cancelled. In 52449268777 the server passed but adb reported
  offline after a zero-test photo launch failure. Retried only that job.
- python3 tools/test_android_runner.py reproduced the missed retry,
  then passed all four tests. After that specific startup failure only,
  wait up to 30 seconds for the same emulator before rechecking that
  it is empty. Reviewed the diff for fail-closed behavior on existing
  installations, unavailable devices, test failures and partial suites.
  No extra test attempts or removals. See the [adb manual](https://android.googlesource.com/platform/packages/modules/adb/+/HEAD/docs/user/adb.1.md).
- Clean staged make check passed 49 Python tests and 322 subtests,
  214 Flutter tests, web build, deployment checks, lint, types and
  required scanners. No schema change. Emulator behavior awaits hosted
  verification. Daybreak returned credits_exhausted. Next test scoped
  assignment and the quantity-only view for attendants.

## 2026-12-29 · T6 · Assign deliveries without showing costs

- Verified d906b26 on main. First loaded the restricted tests and
  reproduced missing DeliveryAssignment. Owners can now assign an
  unreceived order to an active attendant. Verified the immutable
  projection, idempotent replay, audit, direct write denial, wrong
  shop and recipient, revocation and reactivation. Reviewed forced
  row policies, grants and access-version trigger.
- Clean staged make check passed 49 tests and 322 subtests, 214 Flutter
  tests, web build, deployment checks, required scans, typing and lint.
  Disposable PostgreSQL 19 makemigrations --check --dry-run found no
  drift. Fresh migrate, test accounts (59), restricted tests (111)
  passed. Scratch coverage report over purchases and shops/permissions.py
  excluding migrations and check modules measured 99%.
- Seeded an order under purchases 0004 with the previous server,
  migrated, replayed with one audit event and assigned it. Verified
  1250 thousandths and no cost in the output. Passed 21 upgrade checks.
  Hosted checks still pending. Next confirm exact quantities once under
  concurrent owner and attendant submissions. No HTTP or UI here.

## 2026-12-29 · T6 · Confirm assigned quantities

- Verified 49f8824 on main. Started with missing confirmations module.
  The overflow regression also exposed a raw stock_bounds error.
  Now reject the entire submission as a conflict before writing an
  out-of-range movement. Reviewed role separation, fixed search path,
  trigger privileges, quantity comparisons, locking and audit history.
- Clean staged make check passed 49 tests, 322 subtests, 214 Flutter
  tests, web build, deployment, types, lint and required scanners.
  Fresh PostgreSQL makemigrations --check --dry-run, migrate, test
  accounts (59) and restricted suite (117) passed. Scratch coverage
  report measured 99% on purchases and shops/permissions.py excluding
  migrations and check modules. Tested wrong and revoked recipients,
  altered quantities, owner race, cost isolation and reversal.
- Migrated a populated purchases 0005 database including an assignment.
  Eight concurrent retries posted one receipt of 1.250 units worth
  599 cents. All 28 upgrade checks passed. The old Android retry on
  0fafa31 repeated the offline failure. Hosted verification of the
  runner change is pending. Next test reasoned stock adjustments,
  weighted losses and stale count rejection. HTTP and client still open.

## 2026-12-29 · T6 · Stock losses and physical counts

- Verified 785c60f on main. Hosted 52487854187 passed both jobs and
  APK permission inspection. First reproduced the missing adjustment
  calculator, action and service. Reviewed the append-only movement
  constraint, forced role policies, cost validation, replay and stale
  count handling. A count gain has unknown value until priced.
- Clean staged make check passed 52 tests with 323 subtests, 214 Flutter
  tests, web build, deployment, typing, lint and mandatory scanners.
  Fresh PostgreSQL migrate, makemigrations --check --dry-run, test
  accounts (59) and restricted tests (123) passed. Scratch coverage
  measured 99% on purchases plus shops/permissions.py excluding
  migrations and check modules.
- Upgraded a populated purchases 0006 database and applied 0.250
  expiry against 1.250 worth 599 cents. Verified 1.000 worth 479
  cents and 34 upgrade checks. Both owner and attendant paths covered
  a 0.500 shortfall from a 101-cent delivery and retained 51 cents,
  then restored the prior negative quantity and unknown value.
- Hosted jobs pending. Next verify active stock pages, negative flags,
  exact thresholds and prevention of cost or reorder-level disclosure.
  No automatic revenue estimates or ledger postings in this step.

## 2026-12-29 · T6 · Stock and low-stock API

- Verified 1f3571c on main. Three HTTP tests first failed at the
  missing endpoint. Added GET stock and its permission matrix entry.
  Low means at or below reorder level for active products. Unknown
  values remain null. Only owners see costs and reorder thresholds.
  Reviewed bounded pages, signed cursors, session and role checks,
  database function permissions and exact string serialization.
- Clean staged make check passed 52 tests and 332 subtests, 214 Flutter
  tests, web build, deployment checks, lint, typing and required scans.
  Disposable PostgreSQL makemigrations --check --dry-run, migrate,
  test accounts (59) and restricted suite (127) passed. Direct quantity
  projection denied out-of-scope and archived items. Scratch coverage
  was 99% on purchases plus shops/permissions.py without migrations
  and check modules.
- Upgraded purchases 0007 with an existing attendant receipt and loss.
  Both roles saw the same 1000 thousandths, only the owner saw sequence
  2 and 479 cents. Passed 29 upgrade checks. Hosted verification pending.
  Next expose strict purchase, assignment, receiving, reversal and
  adjustment writes and verify both authentication paths.

## 2026-12-29 · T6 · Purchase and stock writes

- Verified c9d0a1e on main. Nine HTTP assertions failed before adding
  five POST routes and permission matrix entries. Reviewed strict JSON,
  byte limits, unknown and duplicate fields, no price responses, CSRF,
  revoked sessions, idempotency and role checks. Both native bearer
  and browser cookie authentication exercised.
- Corrected a mypy error in a malformed-input fixture and reran clean
  make check. Passed 52 tests with 382 subtests, 214 Flutter tests,
  web build, deploy checks, typing, lint and mandatory scans.
  Disposable PostgreSQL makemigrations --check --dry-run, migrate,
  test accounts (59) and restricted suite (132) passed. Coverage 99%
  on purchases plus shops/permissions.py excluding checks and migrations.
  No schema change.
- Hosted Android on 785c60f failed at DDS startup before verification.
  The runner refused to replace an installation. Retried the job on a
  clean emulator. Hosted verification pending. Next let each attendant
  discover their assigned items and their own confirmation status
  without access to prices or another member's deliveries.

## 2026-12-29 · T6 · Attendant delivery history

- Verified 2eea84f on main. Both new HTTP tests initially failed
  with 404. Added a bounded personal delivery list with signed cursors
  and a permission matrix entry. Reviewed access-version scoping,
  cross-shop, other staff, cache controls and the quantity-only fields.
  Confirmation history records the attendant's submission only. Owner
  receipts and reversals remain authoritative.
- A wording assertion caught an incorrect cost description in the API
  guide. Corrected it and checked the owner stock response after an
  attendant received 1.500 kg costing 121 cents for the entire line.
- Final clean make check passed 52 tests with 391 subtests, 214 Flutter
  tests, web build, deploy checks, typing, lint and required scans.
  Disposable PostgreSQL makemigrations --check --dry-run, migrate,
  test accounts (59) and restricted tests (134) passed. Coverage 99%
  on purchases plus shops/permissions.py excluding checks and migrations.
  No schema change. Hosted checks pending. Daybreak credits unavailable.
- Next implement Flutter stock reads for both roles. Preserve unknown
  values, signed thousandths and exact cents on Android and web.

## 2026-12-29 · T6 · Flutter stock reads

- Verified 952e258 on main. Hosted check and Android jobs passed on
  d906b26 through c9d0a1e, including the 785c60f Android rerun.
  Later hosted results pending. Database schema and server unchanged
  since the 134 restricted tests in the previous step.
- flutter test --no-pub test/stock_read_test.dart initially failed
  because the reader was missing. All five cases now pass. Reviewed
  authenticated HTTPS, owner-only low filters, exact field sets, signed
  quantities, unknown values, response bounds and pagination. Use
  BigInt for accumulated cents and a decimal string for the sequence.
- Clean make check passed 52 tests with 391 subtests, 219 Flutter tests,
  web build, formatting, analysis, typing, deploy checks and required
  scanners. The optional flutter test --platform chrome could not
  launch Chromium because the installed launcher has no executable.
  A scratch dart compile js -O2 probe run under Node passed the same
  reader at signed 64-bit maximum value, beyond-safe-integer sequence,
  negative quantity, unknown cost and overflow rejection. Browser and
  device stock interactions remain unverified. Daybreak unavailable.
- Next wire StockQuery into the selected shop on Android and web.
  First test localized owner and attendant stock views, low filtering,
  negative and unknown indicators, pagination and clearing cached
  owner values after shop or role changes. T6 remains open.

## 2026-12-29 · T6 · Bilingual stock and low-stock screens

- Recovered main e7c6888 at tree 0bccd0e. Confirmed both hosted jobs on
  52491889917 passed. Checked the SHA of draft a7bc4cb, then applied its
  tests alone. flutter test --no-pub test/browser_login_test.dart
  test/android_session_test.dart --name stock reproduced the missing
  Android method and six missing browser controls. All seven passed
  after wiring the session and panel into the selected shop.
- Installed a temporary Chromium headless shell from signed Debian
  package metadata. Kept the browser sandbox on and network isolated.
  The first Chromium test exposed a simulated request timeout. Traced
  it to advancing the fake clock before web stream completion. Let the
  browser event loop run during test setup and navigation. No production
  timeouts changed. flutter test --no-pub --platform chrome
  test/browser_login_test.dart test/stock_read_test.dart --name
  'stock|wrong role|low pages' passed all 11 cases with mocked HTTP.
- Reviewed both role projections, PIN lock during a read, revocation,
  shop keys, refresh and offline errors, exact signed quantities, full
  64-bit values, unknown cost and low-stock pagination. No new endpoint
  or migration. Clean staged make check passed 52 tests, 391 subtests,
  226 Flutter tests, web build, formatting, lint, types, deploy checks
  and required scanners. Daybreak returned credits_exhausted.
- Real-device layout, live session interaction and fluent Swahili review
  remain unverified. Hosted jobs pending. Next verify exact owner stock
  adjustments with stale sequence rejection and idempotent retries.
  T6 remains open.

## 2026-12-29 · T6 · Exact adjustment requests

- Verified 136c2c8 on main. pytest -q tests/test_adjustment_request.py
  reproduced rejection of 9223372036854775806 by the 16-digit quantity
  parser. Parse the sequence separately as canonical ASCII decimal
  with room for the next database increment. The regression passed
  with nine invalid-sequence subtests. Quantity limits unchanged.
- flutter test --no-pub test/adjustment_test.dart initially failed at
  the missing request type. All three tests passed. Reviewed the shop
  binding, session checks, CSRF, immutable UUID on retry, exact string
  conversion, loss versus absolute count, and response ID matching.
- Clean staged make check passed 53 tests with 400 subtests, 229 Flutter
  tests, web build, lint, typing, deployment checks and all mandatory
  scans. No schema change. Hosted service checks pending. Android job
  162746056318 could not unpack the emulator archive before any test
  executed. Retry when the sibling job finishes. No change to SDK pins.
- Next verify owner-only adjustment review and confirmation in both
  languages. Keep the same payload after an ambiguous response and
  require a fresh read on a conflict. T6 remains open.

## 2026-12-29 · T6 · Review counts and stock losses

- Verified b596c80 on main. flutter test --no-pub
  test/browser_login_test.dart --name stock failed four cases before
  adding owner controls. Then all eight passed on the VM and again
  with --platform chrome using sandboxed Chromium and mocked requests.
- Owners select count, damage, expiry or theft and review old and new
  quantities before submission. Reviewed separation of owner actions,
  stale conflicts, immutable retries, ambiguous replies, PIN boundaries,
  unknown value warnings and signed quantities on 320 by 568 screens.
  Swahili is marked needs-review.
- Clean make check passed 53 tests with 400 subtests, 231 Flutter
  tests, build/web, deployment, typing, lint and required scans.
  No schema change. GitHub check on 136c2c8 passed. Android emulator
  setup failed there and the individual retry was accepted after
  its sibling finished. Hosted jobs and physical phone UI unverified.
- Next verify authenticated supplier paging, search and owner creation.
  Keep the same ID after an uncertain result. T6 remains open.

## 2026-12-29 · T6 · Supplier requests

- Verified b438003 on main. flutter test --no-pub test/suppliers_test.dart
  failed at the missing supplier module. Re-ran with adjustment_test.dart
  after sharing response ID validation and the authenticated create
  transport. Six tests passed. Reviewed CSRF, session closure, request
  replay, strict page bounds and fields, cursor handling, unsafe names
  and exact search term encoding. Supplier names and IDs only.
- Clean make check passed 53 tests with 400 subtests, 234 Flutter
  tests, web build, typing, analysis, lint and required scans. No new
  endpoint or migration. Hosted checks pending. Next connect the
  supplier directory to stock, test search and paging for both roles,
  and confirm only an owner can add suppliers. T6 is still open.

## 2026-12-29 · T6 · Bilingual supplier directory

- Verified 9956077. flutter test --no-pub test/browser_login_test.dart
  --name 'supplier|stock' initially failed four supplier cases. All 12
  passed after implementation on the VM and with --platform chrome in
  sandboxed Chromium. Reviewed the diff for search, paging, retries
  with a fixed request ID, owner-only creation, and read-only attendant
  access. Swahili remains marked needs-review.
- Clean make check passed 53 tests with 400 subtests, 238 Flutter tests,
  web build, lint, typing and mandatory security scans. No migrations.
  Hosted check and Android passed on b596c80. The b438003 check passed
  but Android could not unpack the NDK. Retried that job unchanged.
  Current hosted jobs and physical device behavior remain unverified.
- Next test exact whole-line costs, supplier scope, unique products
  and separate replay-safe purchase, receipt and reversal requests.
  Keep T6 open for the receiving workflow.

## 2026-12-29 · T6 · Separate purchase and delivery requests

- Verified 452f6c6. flutter test --no-pub test/purchase_request_test.dart
  failed before the order module existed. Then nine tests passed with
  suppliers_test.dart and adjustment_test.dart. Repeated all three
  purchase tests with --platform chrome in sandboxed Chromium.
- Reviewed the diff against orders.py and post_web.py. Quantities are
  thousandths and costs are whole-line cents. BigInt totals stay exact.
  The client rejects duplicate products and cross-shop data, bounds
  requests, and checks each distinct immutable operation's response
  ID. Browser and Android transport tests used mocked HTTP.
- Clean make check passed 53 tests with 400 subtests and 241 Flutter
  tests, web build, lint, types and mandatory security scans. No schema
  or endpoint change. Physical phone, hosted jobs on this revision and
  live end-to-end receipt flow unverified.
- Next connect the owner purchase form to stock and supplier lookup.
  Show a multi-line review, separate delivery and reversal confirmations
  and retry the original payload after lost replies. T6 remains open.

## 2026-12-29 · T6 · Owner purchase review and receiving

- Verified 2359139. flutter test --no-pub test/browser_login_test.dart
  --name 'purchase review|supplier access' first failed four cases.
  The 320 by 568 tests also needed a pump after scrolling and explicit
  scrolling to reach review actions. With stock cases included, all 14
  passed on the VM and with --platform chrome in sandboxed Chromium.
- Reviewed the diff for owner visibility, shop-scoped product and supplier
  selection, invalid precision, exact line totals, and approval of each
  write separately. Simulated lost responses at purchase, receipt and
  reversal. Verified byte-identical retries with mocked HTTP.
- Clean make check passed 53 tests with 400 subtests, 243 Flutter tests,
  web build, types, lint and mandatory scans. No schema change. Swahili
  needs review. Hosted checks, physical device and live UI unverified.
  Receiving and reversing here require the same open screen. Owner
  history and recovery after navigating away are still outstanding.
- Next test attendant-only delivery reads, reject price fields, verify
  the exact assigned quantities and retry confirmation with the same
  ID. T6 remains open for staff workflow and owner recovery.

## 2026-12-29 · T6 · Attendant delivery requests

- Verified 5cb8d66. flutter test --no-pub test/deliveries_test.dart
  failed at the missing delivery module. After implementation all six
  tests passed with purchase_request_test.dart. Repeated separately
  after an asset write warning and got six passes without the warning.
  All three delivery tests also passed with --platform chrome in
  sandboxed Chromium. Transport tests used mocked HTTP.
- Reviewed the diff against delivery_page and confirm_delivery. Reject
  unexpected costs, duplicate items, unsafe units and invalid cursors.
  Only exact counts can create an immutable confirmation. The server
  still decides eligibility. A previous submission is historical only.
- Clean make check passed 53 tests with 400 subtests, 246 Flutter tests,
  web build, lint, types and mandatory security scans. No schema change.
  Hosted check and Android passed on 9956077. Newer CI still pending.
  Daybreak unavailable due to exhausted credits. No physical device
  or live delivery test. T6 stays open.
- Next test product name and unit resolution for assigned items against
  the attendant stock pages. Block confirmation on missing products,
  mismatched units or revoked access. Then add bilingual count entry,
  owner assignment and retrieval of previously saved purchases.

## 2026-12-30 · T6 · Match assigned goods to active stock

- Reconciled main at 8114d07 and verified its full tree. Hosted check
  passed. Android timed out after the earlier suites passed, so retried
  job 162758425648 on a fresh emulator without changing any safeguards.
- flutter test --no-pub test/delivery_counts_test.dart failed before
  DeliveryCounts existed. Repeated with deliveries_test.dart and
  stock_read_test.dart on the VM and with --platform chrome in isolated
  Chromium. All 11 passed on each. Reviewed shop, role, UUID ordering,
  unit, missing stock, revocation and exact three-place count validation.
  Match product IDs across active stock pages and retain only assigned
  names, units, quantities and IDs. No new endpoint or migration.
- Clean make check passed 53 tests with 400 subtests, 249 Flutter tests,
  web compilation, deployment checks, analysis, lint and security scans.
  Daybreak reported credits_exhausted. Hosted checks on the new change
  and physical device behavior unverified.
- Next connect the attendant inbox and test bilingual count entry,
  confirmation, lost replies, conflict and role loss. T6 stays open.

## 2026-12-30 · T6 · Attendant delivery inbox

- Verified 7c71f0c. flutter test --no-pub test/browser_login_test.dart
  --name 'attendant delivery|stock|supplier access|purchase review'
  initially failed eight cases. Two more assertions exposed the missing
  delivery reference during review. Added the reference and reran.
  All 20 passed on the VM and with --platform chrome on sandboxed
  Chromium after flutter gen-l10n refreshed the stale browser test copy.
- Reviewed role visibility, active shop and session lifetime, exact
  physical counts, confirmation history, read denial, stale conflict
  and fixed payload retry. Mocked HTTP on 320 by 568 screens. Swahili
  remains needs-review. No server changes. No physical device test.
- Clean make check passed 53 tests with 400 subtests, 255 Flutter
  tests, web build, lint, types and mandatory scans. Hosted verification
  pending. Next verify owner selection from active attendants and
  assignment by membership ID without prices. T6 remains open.

## 2026-12-30 · T6 · Owner assignment requests

- Verified 58fe38a. flutter test --no-pub test/purchase_request_test.dart
  failed before the assignment module existed. After implementation
  ran with deliveries_test.dart on the VM and with --platform chrome.
  All eight passed on both. Reviewed active attendant filtering, cursor
  handling, duplicate accounts, shop binding, CSRF, session closure
  and retry IDs. Only the membership ID, purchase ID and request ID
  go into the assignment. Server rechecks active membership and order.
- Clean make check passed 53 tests, 400 subtests, 257 Flutter tests,
  web build, lint, types and security checks. An existing Android widget
  test warned that its Edit tap missed the target. Verify the actual
  edit screen before relying on its draft-lock assertion. No migration.
  Hosted CI and physical device verification outstanding.
- Next test owner assignment after a saved purchase. Show the selected
  account ID for explicit confirmation and display the assignment
  reference on success. T6 remains open.

## 2026-12-30 · T6 · Verify draft removal on Android lock

- Verified 9dd9b8e. flutter test --no-pub test/android_login_test.dart
  --name 'background lock drops a product edit draft' failed after
  requiring the English name field. The previous tap missed Edit
  and entered text in the catalog search box. Pump after scrolling,
  require each action to be hittable and check both the original
  value and actual draft before locking. The focused test passed.
- Reviewed the test-only diff. No production or permission changes.
  Clean make check passed 53 tests with 400 subtests, 257 Flutter
  tests without the missed tap warning, deployment checks, web build,
  lint, types and mandatory scans. Hardware lock behavior unverified.
  Next finish the owner assignment UI and test both languages.

## 2026-12-30 · T6 · Assign a saved purchase

- Verified 1988b81. flutter test --no-pub test/browser_login_test.dart
  --name 'owner assigns' first failed in both languages. The first
  implementation still showed an action title after success. Corrected
  it and ran the full focused stock, supplier, purchase and delivery
  group. All 22 passed on the VM and in isolated Chromium with
  --platform chrome, using mocked requests.
- The staff API supplies account IDs only. Reviewed owner access, empty
  filtered pages, current membership selection, price-free confirmation,
  a lost response and retry with the original ID. Show the assignment
  reference after success. Swahili needs review. No new endpoint.
- Clean make check passed 53 tests with 400 subtests, 259 Flutter tests,
  deployment checks, typing, lint, web build and all mandatory scans.
  Old 8114d07 Android retry timed out at VM service connection. Both
  hosted jobs passed for 7c71f0c and 58fe38a. Latest jobs and hardware
  unverified. Next add owner-only purchase history with protected
  paging and server receipt and reversal state. T6 remains open.

## 2026-12-30 · T6 · Owner purchase history API

- Verified 1f1d8cd. Two new purchases.post_checks tests failed with
  missing routes, then all nine passed against a disposable PostgreSQL
  19.0 cluster built from the checksum-verified upstream source. Used
  SCRAM on isolated loopback after a Unix socket was unavailable.
- Reviewed the permission matrix, owner-only pricing, signed shop and
  access-version-bound cursors, concurrent insertion between pages,
  denied and revoked users, and receipt and reversal state. History
  uses current product labels with immutable IDs, units and costs.
- Clean make check passed 53 tests with 409 subtests, 259 Flutter tests,
  web build, lint, types and all mandatory scans. makemigrations --check
  --dry-run found no changes. Empty migrate, test accounts (59) and
  restricted role suite (136) passed. Scratch coverage run -a and
  coverage report measured 99% across purchases and shops/permissions.py
  excluding migrations and checks. No new dependency or migration.
  Hosted CI pending. Android on 9dd9b8e timed out connecting to the VM
  service before the restart test. Requested a clean retry.
- Next strictly decode history, validate whole-line totals, reject
  impossible states and allow only new actions on saved records.

## 2026-12-30 · T6 · Decode saved purchases

- Verified 423fa85. flutter test --no-pub test/purchase_history_test.dart
  failed before HistoryQuery existed. Reran with purchase_request_test.dart
  on VM and isolated Chromium with --platform chrome. Eight passed on
  each. Reviewed active owner sessions, validated timestamps, IDs,
  quantities and exact totals above JavaScript safe integers.
  Only fresh requests may be posted. An existing receipt can only be
  reversed and a reversed receipt permits no write. No migration.
- Clean make check passed 53 tests with 409 subtests, 262 Flutter tests,
  web build, deploy checks, types, lint and required scans. Hosted jobs
  and physical device unverified. Next wire bilingual owner history to
  review, receipt, assignment and reversal. T6 stays open.

## 2026-12-30 · T6 · Reopen saved purchases in English and Swahili

- Recovered main at 52aa381 (tree 59e35bf) after scratch cleanup.
  Read all three project files. Rebuilt the uncommitted screen and
  tests. Require owner-only review, exact KES amounts, Nairobi time,
  assignment state, explicit receipt or reversal and safe recovery
  after a failed page load. No repost when reopening a purchase.
- flutter test --no-pub test/{android,browser}_login_test.dart
  --name 'purchase history|stock, paging' failed 14 cases before the
  screen existed. Expanded stock, delivery, supplier, history and lock
  selection passed 35 on VM. The normal Chromium launcher could not
  open its socket. Repeated --platform chrome using checksum-verified
  Chromium Headless Shell on isolated loopback. All 32 focused browser
  cases passed at 320 by 568. Mock HTTP only. External font requests
  blocked. Reviewed access loss, clearing prices on lock, signed paging,
  lost replies with identical retry IDs and already reversed receipts.
- Clean make check passed 53 tests with 409 subtests, 274 Flutter
  tests, web build, typing, lint, deployment checks and all mandatory
  scans. No endpoint or schema changes. On disposable PostgreSQL 19.0,
  manage.py makemigrations --check --dry-run showed no changes.
  test accounts passed 59. Migrated empty through purchases 0007,
  then migrate to latest passed. All 136 restricted role checks from
  tools/check_services.sh passed including concurrent receipts, counts,
  reversals, role separation, history and low stock. A separate script
  with seed 20261230 checked 25,000 valuation and reversal scenarios
  against Decimal half-up at precision 80. No live services used.
- flutter test --no-pub --coverage --concurrency=2 passed all 274.
  LCOV measured 4008/4248 overall, 1322/1394 purchases and 83/83
  history panel lines. Physical hardware and fluent Swahili review
  unverified. New Swahili marked needs-review. Daybreak reported
  credits_exhausted. No paid action. The previous 9dd9b8e retry
  passed. 52aa381 failed to start DDS before the restart test.
  Retried in a fresh hosted job, leaving install protection intact.
- Next verify both hosted jobs on the new head, reconcile T6 evidence
  and mark it complete only on success. Then start T7 with failing
  tests for balanced journal sequences and exact reversal.

## 2026-12-30 · T6 · Verify purchase recovery and stock acceptance

- Verified e83f7c0 by comparing the remote archive tree with the checked
  index. The previous 52aa381 Android retry passed on a clean emulator.
  Reviewed the role table and decisions against the permission tests
  and client. Two temporary Python documentation assertions failed
  on the obsolete owner-only description and missing role summary.
  Both passed after the corrections. tools/check_docs.py passed.
- Isolated Django test client and PostgreSQL 19.0 with a synthetic
  two-line purchase. Passed the real history response bytes into the
  Flutter HistoryQuery via a temporary flutter test --no-pub harness,
  then sent the generated receipt and reversal payloads through Django
  twice each. Three history states passed. Exact 9007199254741112-cent
  total, one movement per product per action, zero restored value,
  attendant denied each read and reversed order closed. No live HTTP.
- Repeated four restricted PostgreSQL concurrency tests 20 times with
  unittest. All 80 passed including simultaneous owner and attendant
  receipt, duplicate delivery, competing counts and reversal retries.
  The hand example in tests/test_valuation.py gives 65000 cents over
  five units, 13000 for one, 26000 for two. Reversal restores stock
  and value. Supplier, loss, count and low-stock checks passed in the
  preceding 136-test suite.
- An extra Chromium run passed 27 cases then failed the filesystem
  translation check because browsers lack dart:io. Reran the unchanged
  localization_test.dart on the VM successfully. A temporary browser
  test compared all 188 generated strings in each locale against ARB
  values including both placeholders. Both passed alongside all 27
  cases with --platform chrome. No test or scanner rules changed.
- Second clean make check passed 53 tests with 409 subtests, 274
  Flutter tests, web build, formatting, lint, types, deployment checks
  and security scans. No code or schema changes. Hosted run 52729288508
  passed the project job including PostgreSQL and Redis. The first
  emulator failed to start DDS at photo test launch and safely refused
  to replace an installation. Retried the Android job on a fresh runner.
  Job 163198668958 passed all seven tests including both process stages
  and completed the APK manifest check. No safeguard changed.
- T6 complete. Task checkbox and evidence checked with check_docs.py,
  git diff --check and make check-secrets. Physical devices, human
  Swahili review and Daybreak remain unverified. Next write failing
  T7 tests for journal balance and exact reversal across sequences.

## 2026-12-30 · T7 · Balance and invert journals

- Verified a8a9c91 and its archive tree. Start with immutable journal
  arithmetic. Require one positive bigint side per line, integer cents,
  equal debits and credits and at least two distinct account IDs. This
  last rule rejects a self-transfer with no economic effect. Preserve
  each original allocation on reversal. No database posting yet.
- python -m pytest -q tests/test_journal.py failed on missing ledger.
  Four tests and 21 subtests now pass. Checked each prefix and complete
  unwind of 1,024 five-event sequences. A scratch Python check with
  seed 20261230 also exercised 200 sequences of 100 split journals,
  their inverses and 20,000 one-cent mismatches. All passed. Standard
  library trace recorded all 35 executable source lines in journal.py.
- First clean make check caught TRY004 and two B010 findings. Grouped
  entry validation and exercised both immutable fields in subtests.
  Focused Ruff and strict mypy passed. Reviewed the diff. Clean rerun
  passed 57 tests with 430 subtests, 274 Flutter tests, web build,
  deployment checks, formatting, lint, types and mandatory scans.
- No migration, public endpoint or new dependency. Arithmetic cannot
  authorize accounts or prevent a second reversal in storage. Hosted
  results for this step pending. Next write restricted-role tests for
  shop-owned ledger accounts, foreign-shop denial and owner-only access,
  then implement the account schema with forced row-level security.
  Opening balances, atomic posting and linked reversals remain open.

## 2026-12-30 · T7 · Shop ledger accounts

- Restored and verified main at becd9dc (tree a33288c) after scratch
  cleanup. Read the three project documents. Both hosted jobs on
  a8a9c91 passed. The project job for becd9dc passed. Android timed
  out after four tests and was retried on a fresh runner.
- Require an active owner, one account per shop and purpose, immutable
  UUIDs, scoped direct writes and a single creation audit across retries.
  python -m pytest -q tests/test_shop_permissions.py failed on missing
  MANAGE_LEDGER. Restricted unittest ledger.account_checks failed on
  missing ledger.accounts. Added forced row security, a unique shop
  and kind, insert attribution, an audit trigger and the runtime tests
  to the CI suite. Reviewed the diff and PostgreSQL 19 policy semantics.
- The first makemigrations run warned about absent local PostgreSQL.
  Rechecked on isolated PostgreSQL 19.0 compiled from checksum-verified
  source. makemigrations --check --dry-run reported no changes. Both
  fresh migrate and upgrade from becd9dc passed. test accounts passed
  59. All 139 restricted tests passed. Fixed generated migration lint,
  import order and invalid-kind type handling. The first trace omitted
  models.py. Rechecking via Python line events keyed by absolute paths
  covered 123/123 executable ledger and permission lines excluding
  migrations and tests, including all 36 in the model file.
- Clean make check passed 57 tests with 431 subtests, 274 Flutter tests,
  web build, deployment checks, typing, lint and mandatory scans.
  Daybreak reported credits_exhausted. No paid action, new endpoint or
  dependency. Hosted checks for this step pending. Next test persistent
  opening journals, atomic balance checks, retries and cross-shop denial.
  T7 remains open.

## 2026-12-30 · T7 · Persistent opening journals and reversals

- Require one opening per liquid account, signed integer cents against
  capital, atomic entries, an audit, exact inverses and idempotent retries.
  A zero opening needs no posting. A replacement must explicitly reference
  the preceding reversal. See the accounting decision for scope.
- Restricted unittest ledger.posting_checks failed on missing JournalRecord.
  The first implementation changed a shared fixture's visible shops. Moved
  the ledger tests to an independent owner. A separate red test showed a
  deferred check could accept a forward reference. A self-referencing row
  policy recursed, so a SECURITY INVOKER before-insert trigger now requires
  a prior journal for that shop, account and opposite event. The 20 focused
  tests passed with shops.runtime_checks. Reviewed the migration and diff.
- PostgreSQL 19 makemigrations --check --dry-run found no changes. Fresh
  migrate and upgrade from c3907eb passed. manage.py test accounts passed
  59 and the restricted suite passed 146 including concurrent reversals,
  invalid direct writes, forged inverses, stale keys and cross-shop denial.
  Line tracing covered 290/291 executable ledger and permissions lines
  excluding tests and migrations. Clean make check passed 57 tests with
  431 subtests, 274 Flutter tests, web build, deploy checks and scans.
- Android retry for becd9dc passed. Hosted check for c3907eb passed.
  Hosted validation of this change pending. No new endpoint, dependency
  or production operation. Next test the owner opening state, posting and
  reversal HTTP routes with CSRF, role and tenant checks. T7 remains open.

## 2026-12-30 · T7 · Owner opening balances over HTTP

- Require private owner reads, opening, inverse and correction with no
  cross-shop access or duplicate money. Restricted unittest ledger.http_checks
  failed on missing routes (404). Implemented scoped reads of current heads
  and bounded flat string requests via parse_fields. Documented the two
  paths and covered all three methods in the permission matrix. Reversal
  heads return null cents so the inverse cannot appear as an opening.
- The initial combined scratch run used localhost for Django's testserver
  and broke matrix requests. With the test host matching tests/conftest.py,
  all 7 combined tests passed. python -m pytest -q tests/test_permission_matrix.py
  passed 4 with 293 subtests including CSRF and disallowed methods. Verified
  no-store, missing and revoked credentials, wrong role, foreign shop,
  signed 64-bit amounts, strict inputs, conflicts and exact retries.
- PostgreSQL 19 fresh migrate and migrate over 98ff806 passed. No schema
  drift. manage.py test accounts passed 59 and restricted unittest passed
  149. Focused line trace covered 382/383 ledger and permission lines
  excluding migrations and tests. Reviewed the diff. Clean make check
  passed 57 with 451 subtests, 274 Flutter tests, web build, deployment
  checks, lint, types and scans. Both hosted jobs for c3907eb passed.
  Hosted results for this step pending. Next verify exact KES conversion,
  authenticated reads and retry-safe requests on both clients, then the
  bilingual owner screen. T7 remains open.

## 2026-12-30 · T7 · Authenticated Flutter opening requests

- Require exact signed cents in both runtimes, immutable retry IDs, matching
  acknowledgments, strict account state and shop-bound URLs. flutter test
  --no-pub test/openings_test.dart initially failed on missing openings.dart
  and client methods. Added BigInt KES parsing and bounded reads. Opening
  requests carry the observed reversal ID when required. Android uses the
  active-session guard. Both clients reuse the existing CSRF write paths.
- Repeated the focused command. All 4 passed with mock HTTP including
  malformed heads, ambiguous values, maximum magnitude, closed sessions,
  mismatched responses and exact retries. flutter analyze --no-pub reported
  no issues. Reviewed the diff. Clean make check passed 57 Python tests,
  451 subtests, 278 Flutter tests, web build, deployment checks and scans.
  No database, dependency or endpoint change. Hosted check for 98ff806
  passed. Hosted checks for this commit pending. No physical device or
  live account tested. Next verify bilingual owner review, confirmation,
  recovery and revocation on a small screen. T7 remains open.

## 2026-12-30 · T7 · Bilingual opening balance review

- Require an owner-only entry point, shop and signed KES amount visible
  before confirmation, exact retries, safe refresh on conflict and clearing
  on denial. The wallet action uses the current owner capability from the
  shop's product page. Each ledger endpoint independently rechecks access.
  No amounts are saved to the device. Offline recording belongs to T10.
- flutter test --no-pub test/browser_login_test.dart --plain-name
  "opening balances" failed first on the missing owner control in en and
  sw. The first owner fixture also lacked the server's management header.
  Fixed the fixture and reran. All 4 passed at 320 × 568, covering hidden
  attendant controls, offline recovery, invalid precision, lost reply,
  reversal, correction, stale view and revocation. flutter analyze --no-pub
  passed. Swahili is marked needs-review. No fluent review claimed.
- Reviewed the diff and both session bindings. Clean make check passed
  57 with 451 subtests, 282 Flutter tests, web build, lint, types, deploy
  checks and scans. Both hosted jobs on 98ff806 passed. Hosted jobs for
  this step pending. No new endpoint or schema. T7 next action is to
  retain the independent PostgreSQL sequence check in the CI role suite
  and reconcile hosted evidence before starting T8.

## 2026-12-30 · T7 · Verify every persisted opening and replay

- Test that every committed prefix stays balanced and equals independent
  account arithmetic, including negative values, maximum magnitudes,
  repeated corrections and replays of old operations. The existing pure
  journal test enumerates 1,024 five-event sequences and unwinds them.
  Added ledger.sequence_checks to the restricted CI suite. An isolated
  check against the c3907eb model failed on missing LedgerEntry. The
  current restricted unittest passed all 192 prefixes and 192 replays
  across four shops. Checked each journal and account, capital, line
  counts and one audit per operation. No runtime behavior changed.
- Repeated PostingTests.test_concurrent_exact_retries_and_competing_reversals
  60 times under shop_app with zero failures. PostgreSQL 19 migration
  checks, manage.py test accounts (59) and the full restricted suite
  (150) passed. Reviewed the diff and checked matching server sources.
  Clean make check passed 57 tests with 451 subtests, 282 Flutter tests,
  web build, production settings, types, lint and security scanners.
- Hosted check passed for a94c598. Android passed four tests then failed
  to start Dart Development Service before the restart test. The runner
  refused to overwrite the installed app as intended. Requested one fresh
  job in run 52779982895. Daybreak still reports credits_exhausted. No
  paid scan. No claim of device or fluent-language review.
- T7 local criteria pass. Reconcile the Android retry and hosted check
  and Android results for b478eda, e639b4c and this commit before moving
  on. If green, start T8 with failing sale-line tests for server pricing,
  half-up cents, discounts and unknown COGS. Preserve the separate
  restricted attendant boundary. The money and sync audit follows T10.

## 2026-12-30 · T7 · Android restart verification

- Recovered the full GitHub tree at c9dacf4 after scratch cleanup. Read
  AGENTS.md, task.md and this log. Hosted checks passed on a94c598,
  b478eda and e639b4c. On c9dacf4 the project job passed. Android job
  163371648598 passed the vault and photo tests, then failed to start
  Dart Development Service during restart preparation. The installation
  guard correctly stopped a retry. A prior fresh job request was declined.
- Require both restart stages to use Flutter's direct VM service path
  with authentication and origin checks intact. python3 tools/test_android_runner.py
  failed the new case at prepare. Added --no-dds only to prepare and verify.
  The pinned Flutter 3.50.4 test --help --verbose and SDK sources
  (commands/test.dart and test/integration_test_device.dart) confirm
  the optional debug proxy and independent service protections. No
  change to app code, networking, test assertions or installation rules.
- bash -n tools/test-android.sh and all five runner tests passed. Six
  additional simulated prepare failures stopped safely. flutter test
  --no-pub --no-dds test/pin_lock_test.dart test/android_auth_api_test.dart
  passed 20 in an isolated network. Clean make check passed 57 tests,
  451 subtests, 282 Flutter tests, web build, types, lint, deployment
  checks and scans. Reviewed the diff and git diff --check. Daybreak
  reported credits_exhausted. No paid scan. No schema or API change.
- No KVM here. Verify the hosted project and disposable Android jobs,
  including both restart stages and the APK manifest. Only after green
  start T8 with failing sale pricing, discount and unknown cost tests.

## 2026-12-30 · T7 · Require the integration harness and a stopped process

- Hosted project check on f6e7015 passed. Job 163541837814 ran PIN
  preparation but failed to load the integration harness. My direct VM
  change overlooked the custom golden comparator stream. The Flutter
  3.50.4 source in test/flutter_platform.dart subscribes even without
  golden assertions. The runner therefore requires authenticated DDS
  for both phases. Client code, emulator isolation and all test suites
  stay intact. This supersedes the direct connection in the last entry.
- Require evidence the old process exited. Flutter's integration device
  only traces an unsuccessful stopApp. Check the emulator process list
  locally with bounded waits before launching each stage. Fail on empty
  or inaccessible output or a remaining app process. Never print the
  process list or remove an installation. The original DDS launch error
  is intermittent. A stale process is a risk, not a proven root cause.
- python3 tools/test_android_runner.py failed four assertions before
  the fix. Updated the incorrect proxy expectation to require --dds
  and reject --no-dds, retaining both service security assertions.
  bash -n tools/test-android.sh passed. All 6 runner tests passed.
  flutter test --no-pub --dds on pin_lock, android_auth_api and
  android_session passed 42. Isolated PostgreSQL 19 fresh migration,
  test accounts (59) and the restricted suite (150) passed on unchanged
  server sources. The scratch build needed an explicit M4 path.
- Reviewed the diff. Clean make check passed 57 tests, 451 subtests,
  282 Flutter tests, web build, lint, types, deploy checks and scans.
  No new dependency, endpoint or schema. Next verify both hosted jobs
  on this commit before starting T8 sale-line arithmetic.

## 2026-12-30 · T7 verified · T8 sale pricing

- GitHub run 52833516071 passed both jobs on 3586d4a. The first Android
  attempt failed starting DDS in the photo suite before restart. A fresh
  emulator passed the job, including both restart stages and the APK
  manifest. T7 is complete. Keep monitoring intermittent DDS launches.
- T8 first step requires half-up line pricing, discounts independent of
  cost, weighted COGS at application, explicit unknowns and negative
  balances. python -m pytest -q tests/test_sale_pricing.py failed on
  missing sales. Added pure pricing for trusted catalog and stock inputs.
  Five focused tests passed. An isolated Python trace covered 50/50
  executable pricing lines. Compared 20,000 cases against independent
  high-precision Decimal calculations, including large prices, oversells
  and remaining stock value. No differences.
- Reviewed the diff. Clean make check passed 62 tests, 451 subtests,
  282 Flutter tests, web build, production settings, lint, types and scans.
  No new API or schema. Hosted results pending. The caller must load
  locked server data, preserve the prior cost basis and check permissions.
  No sale is persisted yet. Next test explicit cash, M-Pesa and credit
  allocation against priced lines and reject attendant discounts or debt.

## 2026-12-30 · T8 · Split payments and credit

- Require explicit amounts that equal the priced basket, owner-only
  credit and discounts, a customer for credit, and no inferred debt.
  python -m pytest -q tests/test_sale_payment.py failed on missing
  sales.payment. Implemented settlement using the server role, priced
  lines and integer amounts. Amount-only sales stand alone. Partial
  known costs stay separate from incomplete total cost, even when an
  unpriced line was fully discounted.
- All 11 focused pricing and payment tests passed. Trace covered 62/62
  executable payment lines. Independently enumerated 8,192 tender and
  role combinations against a 15-cent total. All matched. PostgreSQL
  fresh migration and drift check passed, as did test accounts (59)
  and the restricted suite (150). No schema, dependency or API change.
- Reviewed the diff. Clean make check passed 68 tests, 451 subtests,
  282 Flutter tests, web build, lint, types, deployment checks and
  scans. Hosted results pending. No database writes or receipt yet.
  Customer membership and ownership must be checked in the posting
  transaction. Next test partial return allocation, excess quantities,
  final residual cents and preservation of unknown line costs.

## 2026-12-30 · T8 · Partial item returns

- Require cumulative refunds and cost reversals to equal original line
  amounts on full return, regardless of partitioning. Reject excess or
  invalid quantities. Preserve an unknown cost. The first python -m
  pytest -q tests/test_sale_returns.py failed on missing sales.returns.
  Implemented cumulative half-up shares using the original sale line.
  Reused the purchase quantity and rounding helpers in sales pricing
  and returns. The purchase calculation itself is unchanged.
- All five return tests passed. Independent Decimal comparison covered
  24,800 return intervals without differences. The focused line trace
  covered 28/28 executable return lines. Fresh PostgreSQL 19 migrate,
  schema drift check, test accounts (59) and restricted tests (150)
  passed on these sources. No new endpoint or schema. Reviewed the
  diff and the caller's responsibility to lock and authorize returns.
- Clean make check passed 73 tests, 451 subtests, 282 Flutter tests,
  web build, lint, types, deployment checks and mandatory local scans.
  Hosted checks pending. T8 remains in progress. Next reconcile hosted
  results, then write tests for idempotent shop-scoped sale creation,
  starting with amount-only sales. Require balanced payment journals,
  deny arbitrary account IDs and keep attendant reads cost-free. Sales
  persistence, inventory linkage, customer validation, refund posting,
  receipts, endpoints and client workflows remain unverified.

## 2026-12-31 · T8 · Android follow-up on 246dc6a

- Hosted project and Android jobs passed on 3d7f9fb and f7fb405.
  Run 52838224338 passed the project job on 246dc6a. Android jobs
  163564873809 and 163568250399 (fresh runner) passed four vault tests,
  then failed starting DDS before the product photo test. The harness
  correctly refused to overwrite an installation. Restart and APK
  verification did not run on this head. Do not count it as green.
- git diff --exit-code from f7fb405 to 246dc6a for client, .github and
  tools found no changes. python3 tools/test_android_runner.py passed 6.
  Next reconcile main, test device readiness at the vault-to-photo
  transition and capture a non-sensitive failure classification before
  changing launch behavior. Keep all suites and installation guards.
  After verification resume idempotent amount-only sales as above.

## 2026-12-31 · T8 · Check emulator readiness before the photo suite

- Require the vault process to exit and a successful empty package lookup
  before photo tests. Four new runner cases failed on the old transition.
  A fifth exposed failed package enumeration continuing under a shell
  conditional. Check its status explicitly, clear stale suite output and
  identify pre-test DDS failures without printing process lists.
- bash -n tools/test-android.sh and python3 tools/test_android_runner.py
  passed (9 tests). Reviewed the diff and git diff --check. Clean make
  check passed 73 tests, 451 subtests, 282 Flutter tests, web build, lint,
  types, deployment checks and mandatory local scans. No test removed,
  no uninstall or broader retry. Daybreak credits exhausted.
- No local KVM. This does not establish the cause of the DDS failures.
  Next check both hosted jobs including photo, restart and APK checks.
  Continue T8 with restricted database tests for idempotent amount sales,
  cash and M-Pesa journal balance and attendant isolation.

## 2026-12-31 · T8 · Persist unitemised cash and M-Pesa sales

- GitHub run 52842213026 passed both jobs on f7f0de0, including Android.
  Recovered the same tree after workspace cleanup. Rebuilt the uncommitted
  tests and service. Require one immutable receipt, balanced journal and
  audit event per accepted key. Record unknown cost without moving stock.
- Restricted unittest sales.amount_checks first failed on missing
  sales.amounts. Earlier combined tests caught a recursive ledger policy.
  Moved predecessor validation into the existing link trigger. Direct
  application sale journals remain denied. Reviewed actor locking,
  scoped trigger permissions, account selection, conflict rollback and
  the diff. No endpoint or new dependency.
- PostgreSQL 19.0 makemigrations --check --dry-run and migrate passed.
  Fresh database manage.py test accounts passed 59. Restricted unittest
  suite passed 157, including concurrent replay, isolation and revocation.
  Migrated from f7f0de0 and reran 14 sale and opening tests successfully.
  Focused line trace covered 49/52 service and 31/31 model lines.
- Gitleaks flagged adjacent query arguments in a test. Asserted the actor
  separately and retained all scanner rules. Clean make check passed
  73 tests, 451 subtests, 282 Flutter tests, web build, lint, types,
  deployment checks and local scans. Daybreak reports credits exhausted.
  Hosted jobs pending. Next verify the authenticated amount sale POST,
  including CSRF, browser and Android access, retries and forbidden fields.
  Item sales, credit, refunds, receipts and client workflows remain open.

## 2026-12-31 · T8 · Submit amount sales over authenticated HTTP

- Four sales.http_checks tests first failed on the missing route.
  Require an active member, CSRF, one credential type, canonical strings,
  exact tender and stable retries. Return only the ID on success. Reviewed
  the diff, permission matrix, payload bounds and denial paths. Browser
  and Android tests reject mixed credentials, revoked access, foreign
  shops, duplicate fields and injected accounts, cost and discounts.
- PostgreSQL 19 migrate and drift check passed. manage.py test accounts
  passed 59 and restricted unittest passed 161. Focused line trace
  covered 44/45 web lines. Bandit flagged the test helper's empty token
  default. Changed absent token to None without any scanner exceptions.
  Clean make check passed 73 tests, 461 subtests, 282 Flutter tests, web
  build, lint, types, deployment checks and mandatory local scans.
- No schema change. Hosted checks pending. Next connect both Flutter
  transports and test quick sale for both roles and languages. Preserve
  the ID on uncertain saves. No live payments, device timing or offline
  durability verified. Item sales, returns and credit are still open.

## 2026-12-31 · T8 · Flutter amount sale requests

- Require positive exact KES input, split remainder in integer cents,
  immutable retries and matching acknowledgments. flutter test --no-pub
  test/amount_sale_test.dart first failed on the missing request type.
  All three tests now pass, including web precision boundaries, unsafe
  paths, wrong replies and closed or inactive sessions. Reviewed the
  existing authenticated transports and diff. No new dependencies.
- Clean make check passed 73 tests, 461 subtests, 285 Flutter tests,
  web build, lint, types, deployment checks and local scans. Hosted
  jobs pending. Next wire the amount screen for owners and attendants,
  test lost acknowledgments, lock and conflicts in both languages.
  No offline persistence or real device timing verified.

## 2026-12-31 · T8 · Quick amount sale in English and Swahili

- Both hosted jobs passed for 34b3f15 (52913927309). The project job
  passed for 6d3dc78. Further hosted results pending.
- flutter test --no-pub test/browser_login_test.dart --plain-name
  "quick amount sale" failed four cases on the missing control. Two
  more exposed first-attempt rejection offering only retry. Wait for
  field scrolling in widget tests. Allow correction after a definitive
  initial rejection. A lost response retains one immutable ID, including
  if the retry itself is rejected. No second post on a double tap.
- Six 320 × 568 quick sale cases passed in both Flutter VM and isolated
  Chromium (--platform chrome). The two exact amount and invalid input
  tests also passed in Chromium. Fonts stayed offline. All 20 Android
  login widget cases passed, including clearing receipts on PIN lock.
  Reviewed both bindings, conflicts, access loss and translations.
  Clean make check passed 73 tests, 461 subtests, 293 Flutter tests,
  web build, lint, types, deployment checks and mandatory local scans.
- Mock HTTP. No physical timing, end-to-end device sale, human language
  review or verification of M-Pesa funds. Swahili marked needs-review.
  Pending retries are in memory only. Durable offline handling belongs
  to T10. Next reconcile hosted results and test item basket validation,
  exact server pricing, duplicate products and per-role discounts before
  posting stock. Item sales, credit and returns remain open.

## 2026-12-31 · T8 · Canonical item basket and tender checks

- Both hosted jobs passed for 6d3dc78. Require one line per product,
  sorted UUIDs, current units, server pricing, owner-only discounts
  and exact payment. Assumed a 100-line bound as for purchases.
  python -m pytest -q tests/test_sale_basket.py first failed on missing
  sales.basket. A further test exposed duplicate pricing when internal
  callers repeated a parsed line. Reject duplicates in both paths.
- Six focused tests and 36 subtests passed. Line trace covered 101/101.
  Independent Decimal comparison passed 3,000 two-line baskets including
  discounts, mixed cost availability and sales beyond available stock.
  Reviewed the diff and separation of request fields from private values.
  Clean make check passed 79 tests, 497 subtests, 293 Flutter tests,
  web build, lint, types, deployment checks and mandatory local scans.
- Hosted results pending. No schema or route changes. Next verify locked
  shop-scoped catalog and inventory snapshots, exclude reversed receipts
  and prevent a catalog edit from racing a sale. Item posting, returns,
  credit and itemised receipt workflows remain incomplete.

## 2026-12-31 · T8 · Read stable item prices and inventory values

- Restricted unittest sales.snapshot_checks first failed on the missing
  helper. A concurrent edit then changed the price before the transaction
  finished. Catalog changes now take the stock lock after the actor lock.
  Verified lock timeout in a second connection and success after release.
  Adding the sales table to the expected RLS set exposed a missing app
  in the test inventory. Included sales and verified forced row security.
- PostgreSQL 19 migrate, schema drift check, manage.py test accounts
  (59) and restricted unittest (167) passed. Six new tests cover current
  price, receipt reversal, free versus unknown stock, stale access,
  archival, concurrency and cross-shop isolation. Focused line trace
  covered 45/45 helper lines. Reviewed the diff and lock ordering.
  Clean make check passed 79 tests, 497 subtests, 293 Flutter tests,
  web build, lint, types, deployment checks and mandatory local scans.
- No schema or route change. Hosted project checks passed for fe712f5
  and 455f20d. On fe712f5 Android job 163820610568 passed four vault
  tests then lost its VM service connection before the photo test ran.
  One fresh runner requested. Reconcile the retry and later hosted jobs
  on resume. No retry policy expanded. Daybreak still unavailable.
- Next write restricted database tests for atomic item sales linked to
  immutable lines, stock movements, balanced tender, known COGS and
  inventory entries. Keep unknown cost explicit. This snapshot helper
  is private to owners. Attendant posting must keep valuation inside
  the trusted database boundary. No item posting or offline queue yet.

## 2026-12-31 · T8 · Post item sales, stock and journal entries together

- Restricted unittest sales.posting_checks first failed to import Sale.
  Seven tests now cover split tenders, owner discounts, forged input,
  cross-shop access, replay, concurrent allocation of 51 and 50 cents,
  negative stock, explicit unknown costs and rollback on journal conflict.
  Fixed a strict mypy fixture annotation. Focused trace covered 77/79
  posting service lines.
- PostgreSQL 19 makemigrations --check --dry-run and migrate passed.
  manage.py test accounts passed 59 tests. Restricted unittest passed
  174 tests under shop_app. Upgrading from 74991c9 then running
  sales.posting_checks, sales.amount_checks, sales.snapshot_checks,
  ledger.posting_checks and purchases.reversal_checks passed 32 tests.
- Reviewed schema and diff, forced RLS, restricted function privileges,
  search path, locks, journal balance and isolation of valuation from
  attendants. Clean make check passed 79 tests, 497 subtests, 293 Flutter
  tests, web build, lint, types, deployment checks and local scans.
- Both hosted jobs passed for fe712f5 on retry, 455f20d and 12d238d.
  Hosted Android for 74991c9 and CI for this step pending at review.
  Next test strict POST /shops/{shop_id}/sales/items including tampered
  baskets and role checks. No item sale route or client in this step.

## 2026-12-31 · T8 · Item sale endpoint

- Two new sales.http_checks tests failed with 404 before adding the
  endpoint. Owners and attendants can now submit shop-scoped baskets.
  Shared the bounded JSON parser with stock writes. Verified duplicate
  keys, client prices and costs, noncanonical quantities, excess bytes,
  changed retries, disallowed discounts, revocation and another shop.
  Reviewed the route, request limits and ID-only response.
- PostgreSQL 19 schema drift check, migrate, manage.py test accounts (59)
  and restricted unittest (176) passed. pytest tests/test_permission_matrix.py
  passed 4 tests and 313 subtests including anonymous access and CSRF.
  Ruff and mypy --strict passed. Clean make check passed 79 tests,
  507 subtests, 293 Flutter tests, web build, deployment and local scans.
- No schema changes. CI for this step and e26817d pending at review.
  Next test immutable Flutter basket requests with exact thousandths,
  half-up line pricing, split tender and authenticated retries on both
  platforms. The seller still needs to verify any M-Pesa payment.

## 2026-12-31 · T8 · Authenticated Flutter basket requests

- flutter test test/item_sale_test.dart first failed on missing SaleLine
  and ItemSale. Preview prices with exact integer thousandths and BigInt
  cents. Apply one half-up rounding per line. Send no prices or costs.
  Reviewed immutable nested data, duplicate rejection, active Android
  session checks, CSRF, response ID validation and retry identity.
- flutter test on item_sale_test and amount_sale_test passed 7 tests.
  All 4 item tests passed in isolated Chromium, including a total above
  JavaScript safe integer precision, overflow and mocked HTTP retries.
  Remote font loading blocked in isolation. flutter analyze passed.
  Clean make check passed 79 tests, 507 subtests, 297 Flutter tests,
  web build, lint, types, deployment checks and local scans.
- No migrations. Hosted project check passed for e26817d. Later CI,
  Android completion and physical timing remain unverified at review.
  Next wire product selection, quantity, owner discounts and checkout
  to both signed-in clients and test both languages and lock behavior.
  The active request remains memory-only until offline work in T10.

## 2026-12-31 · T8 · Pick products and complete online sales

- Four browser_login_test cases failed on the missing item picker. Added
  a searchable paged active catalog, positive quantities, owner-only
  discounts, checkout and the same retry controls as amount sales.
  Editing tests caught the previous total returning after the last row
  was removed. Back now applies edits and clears obsolete tender inputs.
- flutter test on browser_login_test and android_login_test filtered to
  item passed 10 tests. Covered both languages, owner and attendant,
  access loss, split tender, retry and Android lock cleanup. The 8
  browser cases also passed in network-isolated Chromium with mock HTTP.
  Reviewed session wiring, input limits and diff. Marked Swahili
  needs-review. Clean make check passed 79 tests, 507 subtests, 307
  Flutter tests, web build, lint, types, deployment and local scans.
- Both hosted jobs passed for e26817d. Hosted project check passed for
  a3fdd77. Other hosted runs pending at review. Daybreak usage_get still
  returned credits_exhausted. No schema change, live payment verification,
  physical timing or fluent review. Next support repeat taps on a product
  as extra units on the same line and retest rounding and discounts.

## 2026-12-31 · T8 · Repeated taps add one unit to one line

- Two new browser_login_test cases first failed because the second tap
  left the selected quantity unchanged. Merge one unit before rounding
  and retain the fixed whole-line discount. Reject changed prices or
  units, lost discount rights and quantities outside exact range.
- flutter test passed 12 item widget cases and 5 request tests. The
  isolated Chromium run filtered to item passed 11 cases. Reviewed
  bounds, immutable line replacement and the single-line payload.
  flutter analyze and clean make check passed 79 tests, 507 subtests,
  310 Flutter tests, web build, lint, types, deployment and local scans.
  No schema change. A restricted PostgreSQL rerun of the four sales
  suites passed 26 tests. A focused trace hit 32/32 sales web lines,
  77/79 posting, 45/45 snapshot and 49/52 amount service lines.
- Both hosted jobs passed for a3fdd77. Project check passed for 79d4a09.
  Android on 74991c9 and later jobs remain to reconcile. Next test
  original bilingual receipt values across catalog edits and retries,
  keeping costs private and restricting staff to their own receipts.
  Credit, posted returns and offline recovery remain outstanding.

## 2026-12-31 · T8 · Preserve customer-facing receipt details

- Restricted unittest sales.receipt_checks initially failed to import the
  reader. Now the database replaces any submitted snapshot with names,
  quantities, units and selling values under product locks. The reader
  checks membership and actor under forced RLS. Reviewed the allowlist,
  private function privileges, search path and unchanged cost isolation.
- PostgreSQL 19 makemigrations --check --dry-run, migrate, manage.py test
  accounts (59) and restricted unittest (179) passed. Corrected a fixture
  path in the disposable upgrade harness. Migrated a database containing
  an item sale from the previous schema and checked original tender and
  null details. All 29 sales tests passed on that upgrade. Tests cover
  direct snapshot forgery, renamed products, repricing, replay and scope.
- Fixed Ruff mutable migration defaults. Strict mypy and clean make check
  passed 79 tests, 507 subtests, 310 Flutter tests, web build, deployment
  checks and local scans. Both hosted jobs passed for 79d4a09 and the
  project job passed for 3a67376. Other hosted results pending at review.
- Next add authenticated GET /shops/{shop_id}/sales/receipts/{sale_id},
  test no-store and permission boundaries and then read it on the client.
  Older item sales cannot supply reliable original product names.

## 2026-12-31 · T8 · Authenticated read of one sale receipt

- sales.http_checks first failed with 404 for a valid receipt. GET now
  accepts only the shop and receipt UUIDs. It rejects query or body
  data and returns no-store responses. Checked unknown, other shop,
  revoked user, removed attendant, own sale and owner access.
- Diff review and a lower matrix count caught a local route replacement.
  Restored the item POST alongside the new GET before committing. pytest
  tests/test_permission_matrix.py passed 4 tests and 322 subtests.
  PostgreSQL 19 migrate and drift check, manage.py test accounts (59),
  restricted unittest (180) and focused sales.http_checks plus
  sales.receipt_checks (10) passed. No schema change.
- Ruff, strict mypy and clean make check passed 79 tests, 516 subtests,
  310 Flutter tests, web build, deployment checks and local scans.
  Both hosted jobs passed for 3a67376, project check for 82ab8b6.
  Reconcile pending hosted jobs including 74991c9 Android on resume.
- Next test and add authenticated receipt display in both languages,
  verify totals and identity in Flutter and retry failed reads without
  replaying a sale. No external receipt sharing or live payments.

## 2026-12-31 · T8 · View saved receipts on Android and web

- Receipt tests first failed on a missing reader and four bilingual
  checkout cases failed on the missing action. View receipt now reads
  the original sale on demand, checks identity and tender, rejects
  private fields and inconsistent totals and displays Nairobi time.
  A failed lookup retries only GET. Android lock removes the details.
  Reviewed diff, request bounds, active sessions and no-store contract.
- flutter test passed 12 focused widget cases. Six cases passed in
  isolated Chromium with mocked HTTP. flutter test --coverage across
  sale requests, receipt parsing and both login suites passed 113 tests
  with 480/499 Flutter sales lines hit. This is feature coverage only.
  Clean make check passed 79 tests, 516 subtests, 312 Flutter tests,
  web build, lint, types, deployment checks and local scans. No migrations.
- Project checks passed for 82ab8b6 and 00c79f1. Android job 163834498865
  passed vault and photo then failed to start DDS before restart tests.
  The runner refused to replace an installation. Job 163825262305 on
  74991c9 passed vault then stalled after the photo APK install until
  the 30-minute job limit. Requested one fresh runner for each, without
  changing retry guards. Reconcile both reruns and latest CI on resume.
- Next T8 step after verification is a restricted database test for an
  owner-only partial return using the original line, cumulative refund
  and cost, duplicate key and over-return rejection. Credit sales and
  returns remain open. No physical timing, fluent review or offline
  recovery verified. Daybreak unavailable. No deployment or release.

## 2027-01-01 · T8 · Guard both Android restart stages

- Re-read project instructions and restored matching 6e2b0f5 from GitHub
  after scratch cleanup interrupted the prior check. No concurrent changes.
  Both hosted jobs passed on 82ab8b6 after retry and on 00c79f1. Project
  checks passed for 649b457 and 6e2b0f5. On both, vault and photo passed
  but DDS failed to start before the first restart test. Fresh Android
  job 163837940740 on 74991c9 passed prepare, then the VM service
  connection timed out. Automatic approval review declined an Android
  rerun on 649b457 citing a retry limit. No further rerun requested.
- The pinned Flutter integration_test_device.dart starts DDS before VM
  attachment. Neither error establishes a failing PIN assertion. Six
  new simulated cases failed before the fix. Now check emulator status
  and expected package state again after process waits, bound device
  queries and distinguish prepare from verify without logging device
  output. No retry expansion or removal of installations. Reviewed diff.
- bash -n tools/test-android.sh and python3 tools/test_android_runner.py
  passed (11 tests). The first make check raced offline package setup.
  After the verified cache finished loading, git diff --check and clean
  make check passed 79 tests, 516 subtests, 312 Flutter tests, web build,
  lint, types, deployment and local scans. No schema change. Daybreak
  usage_get returned credits_exhausted. No local KVM or proven cause
  of intermittent DDS startup failures.
- Previous isolated pytest tests/test_sale_returns.py passed 5 tests and
  an independent Decimal half-up comparison with seed 20261231 passed
  20,000 random return partitions including unknown costs. No return
  posting yet. Next reconcile both hosted jobs for these guards. Inspect
  any restart stage diagnostic. Once green, test owner-only partial returns,
  duplicate keys and over-returns under the restricted database login.

## 2027-01-01 · T8 · Partial refunds for goods that cannot be resold

- Verified 46ca898 on main and compared its downloaded tree to the tested
  index. Hosted project and Android jobs both passed in run
  53073867444. This run passed both restart stages. The earlier
  intermittent DDS startup problem has no confirmed root cause.
- New restricted sales.return_checks failed first on missing sales.refunds.
  A separate zero-cent case reproduced acceptance of an existing journal
  key. Added an explicit conflict check for those requests. Owner-only
  service validates original discounted revenue and cost, including unknown
  values, under lock. Split refunds cannot exceed the receipt's remaining
  cash or M-Pesa. Identical retries return the original key. No payment sent.
- Forced row policies and insert-only grants protect return history. The
  database rechecks cumulative shares and tender caps, posts and verifies
  a balanced refund journal and writes an audit event atomically. No journal
  for zero cents. Reviewed migration dependencies, trigger privileges,
  fixed search paths, negative cases and staged diff. Opening and reversal
  checks remain in place. No HTTP route, translations or new dependencies.
- Isolated PostgreSQL 19.0 makemigrations --check --dry-run, fresh migrate,
  manage.py test accounts (59), restricted unittest (185) passed. Upgrade
  from 46ca898 after 7 posting tests passed both migrations and 35 checks.
  A separate 57-test Python line trace covered 696/704 executable sales
  lines excluding test files, migrations and line zero. A disposable
  Decimal half-up comparison (seed 20270101) passed 200 allocations and
  200 retries across 20 split sales, including journal sums and cost.
- Corrected Ruff migration tuple and context manager findings. Clean
  make check passed 79 tests, 516 subtests, 11 runner tests, 312 Flutter
  tests, web build, types, lint, deployment and local security checks.
  Daybreak credits exhausted. No physical device, live M-Pesa or deployment.
- Next reconcile both hosted jobs. Test resalable partial returns against
  known, unknown and negative stock before adding the stock movement and
  original cost reversal. Return API, bilingual screens and credit remain open.

## 2027-01-01 · T8 · Value resalable returns across stock shortfalls

- Verified f3d7ad9 on main by comparing the downloaded archive to the
  staged tree. Hosted run 53074657811 was still in progress during local verification.
- pytest tests/test_sale_restock.py first failed on the missing module.
  The stock calculation now splits a return at zero using its original
  cumulative cost interval. Splitting a rounded share again can put an
  extra cent into inventory. Covered stock is marked for reconciliation.
  Preserve unknown cost and distinguish it from a free item. No database
  posting, API or app action for resalable items yet.
- Fixed strict typing of nullable costs in tests. pytest on test_sale_restock
  and test_sale_returns passed all ten cases. An independent Decimal
  half-up comparison passed 25,000 examples (seed 20270101). An isolated
  PostgreSQL sales trace passed 62 tests and hit 742/750 Python sales
  lines including 44/44 for restock, excluding tests and migrations.
- Reviewed diff and boundary cases. git diff --check and clean make check
  passed 84 tests, 516 subtests, 312 Flutter tests, web build, lint, types,
  deployment and local scans. No schema changes or new data access.
  Daybreak credits exhausted. No live payment, deployment or release.
- Next reconcile hosted checks, then implement the restricted database cases for
  a resalable refund that restores stock once and reverses original COGS
  in the same transaction. Include zero refunds, unknown costs and
  concurrent retries. An isolated trial of these tests failed first on
  the missing record_resalable_return service. Keep discarded goods out of stock.

## 2027-01-01 · T8 · Restore resalable goods and reverse original cost

- Verified 1a17c31 and downloaded its matching tree. Both hosted jobs
  passed on f3d7ad9. Project checks passed on 1a17c31, Android still running.
- Restricted sales.restock_checks first failed importing the missing
  record_resalable_return. An owner can now choose a resalable or
  discarded return in the service. Include that decision in replay
  checks. The database derives the prior quantity, writes one linked
  stock movement, reverses known cost and posts the refund and audit in
  one transaction. The service independently checks the stock result.
  Unknown cost stays null. The app role cannot directly insert a return
  movement. Reviewed the diff, trigger scope, grants and ledger balance.
- Corrected strict typing of a fixture UUID. On isolated PostgreSQL 19,
  makemigrations --check --dry-run, migrate on empty, manage.py test
  accounts (59) and restricted unittest (191) passed. Upgrading from
  1a17c31 after 12 tests preserved seven existing discarded returns.
  All three migrations applied and 41 post-upgrade tests passed.
- An independent Decimal comparison verified stock and journal values for
  200 partial returns with 200 retries (seed 20270101). The 68-test
  sales trace hit 796/806 executable Python sales lines, excluding tests
  and migrations. No overall coverage claim. git diff --check and clean
  make check passed 84 tests, 516 subtests, 312 Flutter tests, web build,
  lint, types, deployment and local scans. Daybreak credits exhausted.
- No live payment, deployment or release. Next reconcile hosted jobs
  then finish testing the isolated owner-only return API against the permission matrix and
  restricted login. Resolve the original line by receipt and product
  within the shop. Require explicit disposition, quantity and refund
  tender, reject supplied costs and verify duplicate handling. Bilingual
  app returns and credit sales remain open.

## 2027-01-01 · T8 · Return items from a saved receipt

- Verified 239c56c on main by comparing the downloaded tree to the
  tested index. Both hosted jobs passed on 1a17c31. Run 53075957175 for 239c56c was still in progress.
- On the isolated candidate, the first HTTP test returned 404 on the
  missing route. The matrix then caught missing URL registration. Added
  POST /shops/{shop_id}/sales/returns with a 2,048-byte limit, exact
  fields and mandatory disposition. Resolve one immutable line by sale
  and product in the owner's selected shop and recheck before posting.
  Return only the operation ID. No cost input or output. Reviewed diff.
- Fixed the negative fixture's type annotation. pytest permission matrix
  passed 4 tests and 332 subtests. Isolated PostgreSQL 19 migration and
  drift checks, manage.py test accounts (59), restricted unittest (192)
  and 19 focused HTTP and refund checks passed. Separate Django cookie
  client checks passed for CSRF, a second shop under the same owner,
  mixed credentials, query, size, media type, duplicate fields and replay.
  The 69-test sales line trace covered 838/848 executable Python sales
  lines excluding tests and migrations. No overall coverage claim.
- git diff --check and clean make check passed 84 tests, 526 subtests,
  312 Flutter tests, web build, lint, types, deployment and local scans.
  No migration, new dependencies or app strings. Daybreak credits
  exhausted. No live payment, deployment or release.
- Next reconcile hosted jobs and start Flutter tests for owner-only
  returns from item receipts. Preserve a request ID through an uncertain
  response and test both dispositions, split payments and session loss.
  Keep costs private. Test English and Swahili before enabling the UI.
  Credit sales, physical timing and fluent language review remain open.

## 2027-01-01 · T8 · Bind Flutter refunds to the original receipt

- Re-read AGENTS.md, task.md and the full progress record. Verified
  8894760 against the GitHub tree. No concurrent changes. Both hosted
  jobs passed on 239c56c. Hosted run 53076392372 for 8894760 was still in progress.
- flutter test --no-pub test/item_return_test.dart first failed on
  missing ItemReturn. Bind an immutable operation to one parsed receipt,
  shop and original line. Share quantity validation with sales. Reject
  foreign lines and impossible tender. Because only the server knows
  previous returns, the client permits the two adjacent whole-cent
  amounts when a share is fractional. The server enforces the exact one.
  Reviewed Android session guards, CSRF, acknowledgment checks and diff.
- Fixed a test fixture scope error. flutter test --coverage passed 14
  sale, receipt and refund tests with 23/23 item_return.dart lines hit.
  The system Chromium launcher had no binary. Stopped the stalled launcher.
  Retried flutter test --platform chrome in isolated loopback with
  checksum-verified Debian Chromium Headless Shell. All 14 passed with
  mock HTTP including lost responses, wrong acknowledgments, identical
  retries and closed sessions. A lifecycle warning appeared after success.
- Clean make check passed 84 tests, 526 subtests, 316 Flutter tests,
  web build, analysis, types, deployment and local scans. git diff --check
  passed. No migration or user-facing strings. Daybreak usage_get still
  reports credits_exhausted. No physical timing, release or live payment.
- Next reconcile both hosted jobs. Write failing browser and Android
  widget tests for an owner-only return form on saved item receipts.
  Require explicit disposition, quantity and actual tender. Keep the same
  request for uncertain retries. Clear private state on lock and test
  en and sw, including small screens. UI and credit sales remain open.

## 2027-01-01 · T8 · Return an item from the current receipt

- Read AGENTS.md, task.md and progress in full. Scratch maintenance
  interrupted the earlier widget run. Restored 1158be9 from GitHub and
  verified the tree. No concurrent changes. Hosted project and Android
  jobs passed on both 8894760 and 1158be9.
- Recreated tests before the form. Four cases failed without an owner
  return action. Another four caught the original price being shown for
  partial returns. Show the submitted quantity and refund instead.
  Fixed the mock route and settled scrolling before tapping on a small
  screen. Reviewed diff, permission checks and private state on lock.
- Require an owner, the original shop and receipt, disposition, quantity
  and actual cash and M-Pesa refunded. No payment initiated. Resubmit
  the same operation after an uncertain response. Never replay the sale.
  No action for amount-only, unavailable or attendant receipts.
- flutter test --no-pub on browser_login_test and android_login_test
  passed 10 focused cases. Four browser cases also passed with --platform
  chrome in isolated Chromium using mock HTTP at 320 × 568. The remote
  font request failed offline. flutter test --coverage passed 121 cases
  including both login suites and four sales suites, hitting 618/646
  Flutter sales lines. Verified all ten new translation pairs.
- Clean make check passed 84 tests, 526 subtests, 320 Flutter tests,
  web build, lint, types, deployment and local security scans. git diff
  --check passed. No schema or dependency changes. Daybreak usage_get
  reported credits_exhausted. No fluent Swahili or physical device review.
  Swahili additions are marked needs-review.
- Next reconcile both hosted jobs. Return access is limited to the
  current item receipt. Test opening an older receipt by sale ID under
  owner scope, including a foreign shop, before extending the UI.
  Credit sales and device timing remain open. No deployment or release.

## 2027-01-01 · T8 · Reopen a saved sale by its ID

- Verified 2206f5c on main, including the downloaded Git tree and both
  hosted jobs in run 53136746060. Corrected line breaks in its log.
- Six lookup cases failed without the action. Moved it beside item
  selection after small-screen tests missed the lower button. Two draft
  tests then failed when it disappeared. Keep it visible and disabled
  while entering an amount. Make the saved sale ID selectable.
- Owner lookup uses the existing authenticated shop receipt GET. Check
  the reference before reading and the response identity before display.
  Show original tender, never private cost. No new endpoint, storage,
  schema, dependency or payment. Reviewed role and lock boundaries.
- flutter test --no-pub passed eight focused tests for owners, attendants,
  invalid and mismatched IDs, another shop, return linkage and PIN lock.
  Ten browser cases passed with --platform chrome at 320 × 568, mocked
  HTTP and fallback font offline. flutter test --coverage passed 129
  tests across six suites, hitting 659/688 Flutter sales lines.
- Clean make check passed 84 tests, 526 subtests, 328 Flutter tests,
  web build, types, lint, deployment checks and local security scans.
  git diff --check passed. Verified three en/sw pairs marked needs-review
  in sw. No fluent review or physical timing. Daybreak usage_get still
  reports credits_exhausted. No deployment or release.
- Next reconcile both hosted jobs. For credit sales, test an owner-only
  customer reference under the restricted shop_app login, including
  cross-shop IDs, attendant denial and duplicate retries. No customer
  list, repayments or contact details in this step.

## 2027-01-01 · T8 · Owner-only references for credit sales

- Verified 3490f73 on main against the downloaded tree. Both jobs
  passed in hosted run 53137749093. No concurrent changes.
- pytest tests/test_shop_permissions.py failed on the missing credit
  action. Restricted unittest then failed on the missing Customer model.
  Added MANAGE_CREDIT, a shop-scoped customer UUID and private label,
  creation and resolution services, forced row policies and an audit
  trigger. Only active owners may read or insert. A replay must match
  the original shop, actor and label. No endpoint or client change.
- Fixed mutable migration attributes caught by Ruff. Reviewed diffs
  and grants. The permission suite passed 2 tests and 24 subtests.
  Built PostgreSQL 19.0 from checksum-verified upstream source. Local
  sockets were unavailable, so used a disposable loopback-only network
  with separate test and restricted logins. No live data or credentials.
- manage.py makemigrations --check --dry-run, migrate on empty,
  manage.py test accounts (59), restricted unittest (197) passed.
  Migrated from the previous schema with 8 receipt and return tests
  before upgrade and 13 checks afterward. A 20-test line trace hit
  41/42 service lines, 18/18 model lines and 37/37 permission lines,
  excluding line zero. The unrelated integrity error rethrow was unhit.
- A separate check used 18 creation attempts across three shops. Six
  distinct IDs with identical labels stayed isolated. No label in
  history, no sale or journal posted, only SELECT and INSERT granted.
  git diff --check and clean make check passed 84 tests, 527 subtests,
  328 Flutter tests, web build, deployment checks, types, lint and local
  security scans. No dependency change. Daybreak credits exhausted.
- Next reconcile both hosted jobs. Start failing PostgreSQL tests for
  amount sales on credit, including cash plus M-Pesa plus receivable,
  foreign customer rejection, retry and balance. Count full revenue
  once and only actual receipts in cash flow. Do not enable credit in
  the API until debt and receipt totals are consistent. Item credit,
  physical device timing and fluent language review remain unverified.

## 2027-01-01 · T8 · Unitemised sales with a credit share

- Reconciled e09daab with its downloaded tree. Hosted project checks passed
  in run 53138510522. Android was still running. No concurrent changes.
- Restricted unittest failed on the missing DebtEntry. Added owner-only
  credit to record_amount. Validate the customer in the selling shop.
  Post cash, M-Pesa, receivable, sale and one dated debt in a single
  transaction. Retry comparison includes customer and unpaid amount.
  Receipt totals include credit without a customer ID or label. Public
  credit input remains closed. No new endpoint, dependency or UI.
- Reviewed policies, triggers, calculated totals and grants. A disposable
  reverse SQL test inside a transaction showed that a SELECT by the
  migration role missed stored credit under forced row security.
  Replaced it with a table constraint check. The same test then refused
  rollback on credit history. No production data or deployment.
- Isolated PostgreSQL 19 makemigrations --check --dry-run and migrate
  passed, including an upgrade from e09daab with 8 checks before and
  16 after. manage.py test accounts passed 59 tests. Restricted unittest
  passed 200, including concurrent maximum-cent retries and denied
  direct writes. A separate 45-test trace hit 849/879 executable Python
  sales lines excluding tests and migrations. No overall coverage claim.
- Seed 20270101, 100 synthetic sales and 100 retries matched independent
  account and debt sums. Django test client confirmed owner-only receipt
  access, 404 for attendant and outsider, 401 anonymous. The first POST
  test omitted CSRF. Rechecked 403 without CSRF and 400 for credit
  fields with valid CSRF. No sensitive customer details in the response.
- git diff --check and clean make check passed 84 tests, 527 subtests,
  328 Flutter tests, web build, types, lint, deployment checks and local
  security scans. Daybreak credits exhausted. No physical timing or
  fluent language review.
- Next reconcile both hosted jobs. Test Flutter receipt decoding and
  bilingual display of the unpaid portion for amount sales while
  preserving paid-only receipts and rejecting inconsistent totals.
  Credit entry, itemised credit and credit returns remain open in T8.

## 2027-01-01 · T8 · Original credit on amount receipts

- Restored main after workspace cleanup interrupted the previous test
  run. Re-read AGENTS.md, task.md and progress in full. Verified the
  c1fc915 tree against the prior checkpoint. Hosted project and Android
  jobs passed for both e09daab and c1fc915. No concurrent changes.
- Recreated tests first. flutter test --no-pub failed three credit
  receipt cases on the original client. Accept the server's optional
  positive credit string only for an amount sale. Require exact BigInt
  totals and reject extra fields, including a customer ID. Verify the
  total as well as tender for an immediately saved sale. Show the
  original unpaid share in en/sw without implying a current balance.
- Reviewed the diff and updated docs/api.md. Verified the new localized
  pair and Swahili needs-review marker. All 15 focused cases passed on
  the VM and with --platform chrome at 320 × 568 using mock HTTP.
  Chromium used a fallback font offline and warned about a lifecycle
  message after tests. flutter test --coverage passed 132 tests across
  six suites, covering 669/697 Flutter sales lines. No overall claim.
- Isolated PostgreSQL 19 fresh migrate, drift check and 16 restricted
  sales HTTP, credit and customer tests passed. git diff --check and
  clean make check passed 84 tests, 527 subtests, 331 Flutter tests,
  web build, types, lint, deployment checks and local security scans.
  Daybreak usage_get reported credits_exhausted. No schema or dependency
  changes, physical timing, fluent review, release or live payments.
- Next reconcile hosted jobs. Test explicit credit and customer fields
  as a pair on amount sales. Require owner scope, a current-shop
  customer, exact tender and identical retries in Django and Flutter.
  Do not infer credit from an underpayment. Customer selection and
  itemised credit remain open.

## 2027-01-01 · T8 · Explicit credit on the amount sale endpoint

- Reconciled 1ad1d36 and its downloaded tree. Hosted project checks
  passed in run 53171472765. Android was running. No concurrent changes.
- Before implementation two restricted HTTP tests returned 400 where
  an owner should succeed and an attendant should get 403. Flutter
  could not build the missing AmountSale.credit request. The existing
  paid shape is unchanged. Accept only a complete customer and credit
  pair plus explicit tender. Reuse current server settlement, scoped
  customer lookup and idempotency. Updated the API and decision notes.
- Reviewed the diff, including cash and M-Pesa zero handling shared with
  returns. Browser and Android requests retain the same ID and payload
  on retry. The 11 focused Dart tests passed on the VM and in isolated
  Chromium. A channel warning appeared after the browser tests. Six
  suites passed 133 tests under flutter test --coverage, hitting 679/707
  Flutter sales lines. No new strings, schema, dependency or route.
- Isolated PostgreSQL 19 makemigrations --check --dry-run, migrate,
  18 focused restricted tests, 59 account and 202 restricted tests
  passed. pytest permission matrix passed 4 tests and 332 subtests.
  Checked cookie CSRF, mixed credentials, bearer, wrong shop, wrong
  role, unknown customer, invalid money and conflicting requests.
- Seed 20270101, 100 synthetic HTTP sales plus 100 retries and 100
  receipt reads matched the independently summed ledger and debt.
  No duplicate debt, customer label or ID in the receipt response.
  git diff --check and clean make check passed 84 tests, 527 subtests,
  332 Flutter tests, web build, lint, types, deployment checks and
  local scans. Daybreak credits exhausted. No live payment or release.
- Next reconcile hosted jobs. Test an owner-only customer picker source
  for credit sales with bounded pages, scoped cursors, private labels,
  safe retries and no contact fields. The credit request is not yet
  available from the sales screen. Item credit and returns against
  credit remain open, as do physical timing and fluent review.

## 2027-01-01 · T8 · Customer choices for credit sales

- Reconciled 0162b13 and its downloaded tree. No concurrent change.
  Run 53171472765 passed project checks but DDS failed to start at
  restart verification before the test ran. The runner correctly
  refused to replace the existing installation.
  Project checks passed for 0162b13 in run 53172261234.
  Android was still running.
- Before implementation, restricted HTTP checks saw two unexpected
  404s and a missing page limit. pytest tests/test_permission_matrix.py
  then failed on the new route until both methods were registered.
  Retest passed 4 tests and 342 subtests. Reviewed git diff including
  authorization, CSRF, no-store responses, role and shop isolation,
  idempotency, token revocation and the service test registration.
- Owners can create and page through private references. Limit each
  page to 50 IDs and labels. Sign continuation cursors for the shop,
  membership and access version. Recheck access on each request.
  Never match by label. No new dependency, schema or display strings.
- PostgreSQL 19 makemigrations --check --dry-run and fresh migrate
  passed. Isolated Django tests passed 21 focused checks, 59 account
  tests and 205 restricted tests. Separate HTTP checks created 107
  synthetic references twice, read pages of 50, 50 and 7 in order,
  rejected cursors in another shop of the same owner and confirmed
  no debt or journal entry. No external customer data.
- git diff --check and clean make check passed 84 tests and 537
  subtests, 332 Flutter tests, web build, lint, types, deployment
  checks and local security scans. Daybreak usage_get still reported
  credits_exhausted. Physical timing and fluent review remain open.
- Next check hosted project and Android results, then test Flutter
  customer queries and retry-safe creation under both authentication
  methods. Connect the owner picker to the amount form for full and
  split credit. Itemised credit and returns against credit are open.

## 2027-01-01 · T8 · Flutter customer requests for credit

- Reconciled b1ac6e1 and verified the archive against the staged tree.
  Both hosted jobs for 0162b13 passed in run 53172261234 including
  Android restart. The earlier intermittent DDS failure remains
  unexplained. Project checks passed for b1ac6e1 in run 53173214186.
  Android was still running.
- flutter test --no-pub test/credit_customers_test.dart initially
  failed to compile because CustomerQuery and CustomerWrite were
  missing. Implemented shop-scoped ID and label pages, immutable
  retries, strict fields, printable labels and UUIDv4 validation.
  Use existing HTTPS, CSRF and response ID checks on both clients.
  Keep labels out of URLs and distinguish equal labels by ID.
- Reviewed the staged diff and rejection paths. All three focused
  tests passed on the VM and with --platform chrome in isolated
  Chromium using mocked HTTP. A lifecycle channel warning followed
  the browser tests. A separate local test decoded three Django
  responses containing 107 synthetic 120-code-point labels with
  non-BMP characters. All IDs and labels matched across pages.
  flutter test --coverage passed 136 tests in seven suites, hitting
  713/741 sales lines and 34/34 in credit_customers.dart.
- git diff --check and clean make check passed 84 tests, 537 subtests,
  335 Flutter tests, lint, types, deployment checks, local scans and
  web build. No schema, endpoint, dependency or display strings changed.
  Daybreak unavailable. No device timing, fluent review or live calls.
- Next reconcile hosted results and test owner-only customer choice
  and creation in the amount form in both languages. Hide credit for
  attendants and item sales. Clear private state on lock or shop change,
  preserve IDs on uncertain replies and verify full and split credit.
  Itemised credit and returns against credit remain separate T8 steps.

## 2027-01-02 · T8 · Owner credit checkout for amount sales

- Reread AGENTS.md, task.md and this log. Reconciled 0d9c5e2 and
  verified the archive's tree. Both hosted jobs passed for b1ac6e1
  and 0d9c5e2 including Android restart. No concurrent change.
  The interrupted checkout work was absent from main. Rebuilt it
  test first and reran verification from scratch.
- Before implementation flutter test --no-pub failed on missing
  CreditDraft, Credit and Mkopo. Focused retest passed 16 cases on
  the VM. Added owner-only selection, customer creation and a live
  unpaid preview. Use the same integer-cent draft for preview and
  submission. Only explicit credit mode treats blank payment fields
  as zero. Item baskets still hide the option.
- Reviewed the staged diff, session boundaries, role loss, uncertain
  retries, field clearing and bilingual strings. The chooser uses
  IDs even with repeated labels. The selection disappears on lock.
  New references persist independently of a sale. No schema,
  endpoint or dependency change. Swahili marked needs-review.
- The system browser launcher had no executable. Retried flutter test
  --platform chrome with checksum-verified Debian Chromium headless
  in an isolated network. All 14 cases passed using mocked HTTP.
  External fonts were unavailable. flutter test --coverage passed 145
  cases in seven suites, hitting 879/923 Flutter sales lines and
  101/112 customer picker lines. Covered 320 by 568, denied access,
  interrupted customer and sale responses and rejected overpayment.
- git diff --check and clean make check passed 84 tests, 537 subtests,
  344 Flutter tests, web build, lint, types, deployment checks and
  local security scans. Daybreak usage_get reported credits_exhausted.
  No fluent review, physical timing, production calls or release.
- Next reconcile hosted checks. Test price_basket on discounted
  itemised credit and unknown cost before changing record_items.
  Verify the journal can hold six lines for three tenders plus
  revenue, COGS and inventory. Require one debt and stock issue on
  replay, shop and role checks, atomic rollback and safe returns.

## 2027-01-02 · T8 · Credit shares in server basket pricing

- Reconciled 78984f3 and verified its downloaded tree. Both
  hosted jobs were running in 53208941817.
- python -m pytest -q tests/test_sale_basket.py initially failed two
  cases because price_basket rejected credit arguments. Retest passed
  8 tests and 36 subtests. Pass the credit amount and customer UUID to
  the existing settlement checks. Never infer credit from a shortfall.
  No posting, HTTP or screen change in this step.
- Reviewed the diff for owner checks, exact totals after discounts,
  unknown cost and negative stock. A separate Decimal half-up oracle
  with seed 20270102 matched 1,000 synthetic baskets for revenue,
  payment shares and COGS. All 1,000 one-cent excesses were rejected.
- Isolated PostgreSQL 19.0 drift check, fresh migrate, 59 account tests
  and 205 restricted service tests passed. git diff --check and clean
  make check passed 86 tests, 537 subtests, 344 Flutter tests, web build,
  deployment checks, lint, types and local scans. Daybreak unavailable.
  No schema, dependency or localization change.
- Next reconcile hosted checks and run restricted record_items tests
  for full and partial credit. Enforce owner and shop membership, six
  balanced lines for mixed tender with known cost, one debt and one
  stock issue per line on replay, rollback and private receipts.
  Credit entry for item sales and returns against credit remain open.

## 2027-01-02 · T8 · Itemised credit posting and private receipts

- Reconciled 72a2fc1 and its verified tree. Both hosted jobs passed
  on 78984f3 in run 53208941817. Project checks passed on 72a2fc1 in 53209564089.
  Android was still running.
- Three PostgreSQL tests first failed because record_items did not
  accept credit. Under the restricted application login all 31 focused
  checks then passed. Checked direct insert denial, a mismatched tender
  after line creation, duplicate labels, concurrent retries, negative
  stock, unknown COGS and receipt privacy. Replays compare all three
  shares and the customer. Reread the change against the original SQL
  trigger. Only sale journals may reach six lines. The receivable and
  one debt share the sale ID, date and transaction with stock and audit.
- Built checksum-verified PostgreSQL 19.0 for isolated tests. Ran
  manage.py makemigrations --check --dry-run, migrate, test accounts
  (59) and 208 restricted checks. In a separate database, migrated
  from the preceding schema with a paid sale, verified that receipt,
  reversed both migrations, wrote a paid sale and upgraded again.
  After mixed credit, reversal stopped at item_credit_history and
  both the 550-cent debt and the original receipt remained readable.
- Seed 20270102, 100 discounted item sales submitted twice produced
  100 debts, 100 journals and 100 stock issues. All six account totals
  matched separate Decimal calculations. No customer labels or IDs
  appeared in the 100 receipts.
- First make check stopped at Bandit B101 in a test. Replaced the
  optimisable assertion with explicit test failure. Repeated database
  checks and clean make check passed 86 tests, 537 subtests, 344
  Flutter tests, web build, lint, types, deployment checks and local
  scans. git diff --check passed. Daybreak credits exhausted. No
  dependency, public route, client or display string change.
- Next reconcile hosted checks. Test a distinct item_credit receipt
  kind on the server and Flutter. Existing strict receipt tests reject
  credit on the paid items shape. Preserve those assertions, reject
  inconsistent totals and keep returns unavailable
  for unpaid items until debt reversals can be posted atomically.
  Then add strict item credit HTTP input and owner checkout. The
  current items endpoint still accepts paid sales only.

## 2027-01-02 · T8 · Itemised credit receipts

- Reread AGENTS.md, task.md and this log. Reconciled the verified
  bfbefea tree. Both hosted jobs passed on 72a2fc1. Run 53210413821
  passed project checks on bfbefea. Android failed starting DDS before
  restart prepare. Retried just the failed job on a fresh runner.
- The restricted posting assertion failed on kind items, and three
  focused Flutter cases failed before the change. Introduced item_credit
  for original credit with nonempty item details. Preserve the strict
  paid receipt format. Validate line and tender sums, reject duplicate
  lines and extra fields and hide paid-only returns for item credit.
  No new screen text, dependency, route or schema. The items write
  endpoint still accepts only paid sales.
- Retested 31 restricted checks and 12 focused Flutter tests on VM and
  Chromium including English and Swahili at 320 by 568. Flutter decoded
  100 synthetic PostgreSQL receipts, matching line revenues, total and
  credit after discounts. Seed 20270102, 200 submissions including
  retries, 100 debts and stock issues, no customer names or IDs.
  flutter test --coverage passed 148 tests, 880/924 sales lines and
  81/81 receipt decoder lines. No fluent review or device timing.
- Isolated PostgreSQL 19.0 makemigrations --check --dry-run, migrate,
  59 account and 208 restricted tests passed. Reviewed diff. Clean
  make check passed 86 tests, 537 subtests, 347 Flutter tests, web
  build, lint, types, deployment checks and local scans. git diff
  --check passed. Daybreak usage_get reported credits_exhausted.
- Next reconcile CI and finish the refund guard. In an isolated copy
  both refund services and a direct insert accepted a partial refund
  against the paid share of a mixed credit sale. Three assertions failed.
  Validate a service check and restrictive insert policy before exposing
  any credit input to the items endpoint. Then test strict owner-only
  item credit writes and checkout. Debt-aware returns remain open.

## 2027-01-02 · T8 · Protect credit sales from payment-only refunds

- Read AGENTS.md, task.md and this log. Verified main at 3e20bd6
  against its downloaded tree. Both jobs passed on bfbefea after
  retry. Project checks passed on 3e20bd6. Android timed out attaching
  to the VM service before restart prepare. Retried the failed job.
- Rebuilt the disposable toolchain and restored the regression tests
  after workspace cleanup. Under shop_app, sales.return_checks failed
  three assertions. Returning half a 2,550-cent mixed sale for the
  1,275 cents paid was accepted by both dispositions and direct insert.
  The payment-only service now rejects any sale with original credit.
  Migration 0009 adds a restrictive insert policy scoped to the line,
  sale and shop. It leaves historical entries and exact retries intact.
- Reviewed the diff. Tested on checksum-verified PostgreSQL 19.0 over
  isolated loopback. manage.py makemigrations --check --dry-run, migrate,
  23 focused, 59 account and 210 restricted tests passed. Migrated an
  existing paid sale, return and mixed credit sale from 0008 to 0009,
  back to 0008 and up again. The old return replayed once, a second
  paid return succeeded and a blocked refund left the debt unchanged.
- git diff --check and clean make check passed 86 tests, 537 subtests,
  347 Flutter tests, web build, strict types, deployment checks and local
  security scans. No new dependency, public route or localized text.
  Daybreak usage_get returned credits_exhausted. No external scan.
- Next reconcile hosted jobs. Test owner-only item credit HTTP requests
  with both customer and positive credit, reject short tenders and
  foreign customers and prove exact retries create one debt and stock
  issue. Then wire checkout. Debt-adjusting returns remain open.

## 2027-01-02 · T8 · Owner item credit through the sales API

- Reconciled 8c0ab4c and its downloaded tree. Both hosted jobs passed
  on 3e20bd6 after the Android retry. The original timeout remains
  unexplained. No CI setting or retry guard changed.
- The restricted sales.http_checks suite first failed two assertions.
  Valid owner credit and attendant credit both returned 400. Reused the
  exact field-set check for both kinds of sale. An owner must name a
  shop customer and an explicit positive credit share. Rechecked the
  diff against the pricing and posting services. Neither a shortfall
  nor a supplied total can create a debt automatically.
- Reran 32 focused PostgreSQL tests. Checked absent credentials, other
  shops, wrong role, malformed shares, full credit, changed replays,
  private receipts and a 409 for the payment-only return operation.
  Fresh migrate, makemigrations --check --dry-run, 59 account and
  212 restricted tests passed. No migration, route or dependency added.
- In a disposable test with fake SMS, submitted 50 synthetic discounted
  Flutter baskets to Django's session-authenticated test client. Missing
  CSRF was rejected. Every one-cent mismatch failed. Two submissions
  per valid basket yielded 50 debts, 50 journals and 50 stock movements.
  Flutter decoded all 50 receipts with matching shares and quantities.
- Clean make check passed 86 tests, 537 subtests, 347 Flutter tests,
  web build, lint, strict types, deployment checks and local security
  scans. Rechecked docs and secrets after logging. Daybreak unavailable.
- Next reconcile CI and finish the owner item checkout in both languages.
  Verify lost-response retries, exact credit previews, staff exclusion
  and lock clearing before tackling credit returns.

## 2027-01-02 · T8 · Owner item credit checkout

- Verified main and the archived tree at 62ad361. Both hosted jobs
  passed on 8c0ab4c in run 53240615069. Reconciled the API and client
  diffs before applying the independently tested checkout work.
- Four owner browser widget cases failed before the change. The new
  item sale unit test could not construct credit. On the original UI
  both Android item lock cases failed at customer selection, while the
  existing amount cases passed. The old expectation of no credit on a
  basket now explicitly requires it for owners and forbids it for staff.
- Reused the localized picker and credit fields. Sum discounted line
  cents, reject an invalid customer or changed total and keep the same
  immutable body and request ID after an uncertain response. Editing
  the basket clears the selection. Checked the diff for privacy and
  integer precision. No new strings, schema changes or dependencies.
- flutter test --no-pub and --platform chrome passed 15 focused cases
  each. Chromium ran on isolated loopback without external fonts.
  flutter test --coverage passed 155 tests in seven suites including
  both languages at 320 by 568, Android lock and lost-response checks.
  Flutter sales coverage was 902/946 lines, item_sale.dart 65/65.
  The same checkout code produced the 50 API round trips above.
- git diff --check and clean make check passed 86 tests, 537 subtests,
  354 Flutter tests, web build, deployment checks, lint, strict types
  and local scans. Daybreak unavailable. No physical timing or fluent
  review. No real messages, payments or deployment.
- Next reconcile hosted results and test return allocations across
  debt and money received. Keep the payment-only service restricted
  to fully paid original sales until atomic credit reversal exists.

## 2027-01-02 · T8 · Credit return allocation, calculation only

- Verified main at 2c8c271 and the downloaded tree. Checked the
  receipt, payment, return and journal constraints. Documented a
  working assumption in accounting.md and questions.md. Reduce the
  outstanding debt on that sale first. The owner specifies any money
  actually refunded. Never allocate against another receipt or infer
  a payment. No change to posting, public routes or the refund guard.
- python -m pytest -q tests/test_credit_returns.py first failed importing
  plan_credit_return. Corrected Ruff C408 in the fixture. With the
  existing sale return suite, 10 tests and 48 subtests passed. Strict
  mypy passed. Reviewed the diff for overflow, invalid cents, exhausted
  tender, unknown cost and partial allocations crossing the debt limit.
- First standalone oracle lacked Django settings. Reran with the test
  settings and Decimal half-up at precision 80, seed 20270102. Across
  10,000 synthetic sales, all 33,987 cumulative allocations matched and
  each additional one-cent payout was refused. No debt or tender left
  after a complete return.
- Isolated PostgreSQL 19 fresh migrate, migration drift, 59 account
  and 212 restricted tests passed. Clean make check passed 91 tests,
  585 subtests, 354 Flutter tests, web build, deployment checks, strict
  types and local scans. Compared the checked tree with the index.
  Only the progress log differed. Rechecked docs, secrets and git diff
  --check. No schema, dependency or localization changes. Daybreak
  reported credits_exhausted. No physical timings or fluent review.
- GitHub Actions snapshot before this push
  - 62ad361 android in_progress, check success
  - 2c8c271 check in_progress, android in_progress
- Next reconcile hosted CI, then write restricted PostgreSQL tests
  for an append-only debt reduction linked to the original shop,
  customer, sale and return. Exercise a resalable return with cash,
  M-Pesa, receivable, sales returns, inventory and COGS. The current
  return journal allows five entries and this case needs six. Verify
  balanced posting, concurrent retries, rollback, shop isolation and
  migration safety before opening any credit return path. T8 is open.

## 2027-01-02 · T8 · Atomic credit returns under the application login

- Reread all three project files at 9433dcf. Reconciled hosted check
  and Android success for 62ad361, 2c8c271 and 9433dcf after retry.
  Require one owner-authorized reduction, stock change when resalable,
  balanced journal and audit on concurrent retry. Keep receipts immutable.
- Added a link from the return to the original debt. Deduct outstanding
  credit first across all lines. Repayments come later at T13. Recheck
  allocation in PostgreSQL, limit six entries to valid journal shapes
  and keep the payment-only path closed to credit. No new public route.
- Isolated PostgreSQL 19 with synthetic fixtures. Restricted Django
  sales.credit_return_checks first failed on the missing service, then
  on the database rules. 29 focused tests passed after implementation.
  The full suite caught Django collecting related objects before DELETE.
  Added a failing linked-debt case. Left deletion to PostgreSQL with
  its FK and unchanged grants. Both empty and linked deletes now fail
  at the database as required. No test or rule removed.
- manage.py makemigrations --check --dry-run and migrate passed.
  manage.py test accounts passed 59 tests. The check_services.sh
  restricted suite passed 217. Upgraded a prior schema with sales
  and a paid refund, reversed both migrations and upgraded again.
  Old paid replay and new posting passed. Reverse migration refused
  to discard a credit return and preserved the debt and journal.
- Seed 20270102 split 1 kg into 100 partial returns, each submitted
  twice. All cumulative quantities and valuations matched independent
  Decimal half-up calculations. Exactly 100 reductions or linked returns,
  movements and audit events. 2500 cents reconciled to 1500 receivable,
  400 cash and 600 M-Pesa, restoring 101 cents of inventory.
- Reviewed staged changes, RLS, trigger privileges, journal totals,
  checkout tree and reverse guard. Clean make check passed 91 tests,
  585 subtests, 354 Flutter tests, web build, static checks, deployment
  settings and local security scans. Rechecked docs, Gitleaks and
  git diff --check with this entry. Daybreak reported credits_exhausted.
  No release, device timing, fluent review or credit return UI verified.
- Next reconcile hosted CI and test the existing owner returns API
  with explicit debt_reduction_cents, including zero. Reject payment-only
  credit retries and check actual cash and M-Pesa amounts. Then provide
  an owner preview and confirmation in both languages. T8 remains open.

## 2027-01-02 · T8 · Confirm debt reduction on the owner returns API

- Verified b3bee2e on main by head and archive tree. Hosted check and
  Android still running. Require explicit nonnegative reduction on
  credit returns only, even after the debt is cleared. No inferred
  payout, customer ID or debt ID from the caller. No payment initiated.
- Restricted Django sales.http_checks initially failed twice with 400
  for the new shape. Added strict parsing and dispatch to the locked
  credit service. Verified both half returns and later retries, missing
  and changed reductions, staff and cross-shop denials and no duplicate
  stock or journal. Original receipt and debt stay unchanged.
- 31 focused PostgreSQL tests passed. Fresh migrate, migration drift,
  59 account tests and 218 application-role tests passed. Clean make
  check passed 91 tests, 585 subtests, 354 Flutter tests, web build,
  types, deploy settings and local scans. Reviewed diff and compared
  the clean checkout tree with the index. Only progress differed.
  Rechecked docs, git diff --check and Gitleaks including the synthetic
  probe. No migrations or dependencies added. Daybreak out of credits.
- Next verify hosted CI and provide an owner-only read-only preview
  of the exact reduction, money out and per-account limits for the
  requested quantity, including earlier returns and stale previews.
  Then wire explicit confirmation in en and sw. T8 remains open.

## 2027-01-02 · T8 · Owner preview for a credit return

- Verified 17d216f by head and archive. Hosted check and Android for
  b3bee2e and 17d216f still in progress. Require a read-only preview of
  a particular shop, receipt, product and quantity, without identity,
  cost or history. Never reserve goods or infer the payout split.
- Restricted preview test initially failed 404 instead of 401. Added
  a private GET route and permission matrix entry. Aggregate all mutable
  amounts in a single statement. Share refund limits with posting and
  recheck under lock on confirmation. Reject stale amounts, duplicate
  parameters, excess quantity, paid receipts, revoked credentials,
  staff and other shops. No changes to the original receipt response.
- Ran Django sales.http_checks and sales.credit_return_checks under
  shop_app, 19 passed. Reran all 14 sales HTTP tests with the additional
  paid-receipt denial. Fresh schema and drift check, 59 accounts and
  219 restricted PostgreSQL tests passed. pytest on the permission
  matrix and sale returns passed 9 tests and 351 subtests. Ruff initially
  classified imports differently from the scratch root. Ran ruff check .
  and ruff format --check . from server successfully without exclusions.
- Clean make check passed 91 tests, 594 subtests, 354 Flutter tests,
  web build, strict types, deployment and local security checks. Reviewed
  the changes, compared the index with the checked tree except progress
  and reran git diff --check, docs and Gitleaks. No new public paths or
  dependencies. Daybreak has no remaining credits. Device use unverified.
- Next reconcile hosted results and connect this preview to the owner
  credit-return screen in en and sw. Confirm actual money separately,
  test retry identity and keep paid-only controls off credit receipts.
  T8 remains open.

## 2027-01-02 · T8 · Review and confirm credit returns on Android and web

- Verified e33ec62 on main by head and archive. Keep the original
  paid-only controls blocked for credit sales. A separate owner action
  must show the debt reduction, cash and M-Pesa limits and money to
  refund before recording the actual split. Preserve the identical
  operation on uncertain delivery. No money is sent.
- Both localized browser widget tests initially failed at the missing
  action. Added a bounded authenticated preview tied to the receipt,
  product and quantity. Reject malformed or inconsistent responses.
  Require the confirmed split, clear stale previews after rejection
  and reuse the immutable request after a lost response.
- flutter test --no-pub passed both focused widget tests and all five
  item return tests, including the Android transport, a zero reduction,
  identity mismatches and invalid limits. The extra coverage run in a
  reused directory failed on a missing shader and stale generated sw
  text. Confirmed the old label in generated output. Fresh setup and
  flutter test --no-pub --coverage passed all 355 tests. Flutter sales
  hit 992/1052 lines including 37/37 in the preview reader. No exclusions
  added. Python trace of 90 sales tests hit 1111/1139 reported lines
  including module entries, excluding tests and migrations.
- Synthetic Django client against isolated PostgreSQL, application
  login. Replayed each of 50 sales and 100 half returns. Exactly 150
  journals balanced, all receipts unchanged and cash, M-Pesa and
  receivable netted to zero. Initial POST p95 was 201530 microseconds
  on this runner, excluding entry time and network. In ten races
  between different keys for a single full return, only one posted
  each time. Each left one stock movement, audit event and six entries.
- Chromium launcher lacked its executable and a concurrent web test
  compilation exited unexpectedly. Verified Debian metadata signatures
  and package hashes and used a scratch Chromium 156 headless shell.
  flutter test --no-pub --platform chrome passed all 12 focused quick
  checkout and credit return cases in en and sw. Loopback only, mocked
  HTTP, external fonts unavailable. No dependency added to the project.
- Clean make check passed 91 tests, 594 subtests, 355 Flutter tests,
  web build, deploy checks, strict types and local scans. Reviewed the
  diff, receipt identity checks, owner-only wiring and replay handling.
  Compared the checked tree against the index except progress, then
  rechecked docs, Gitleaks and git diff --check. Hosted check passed
  for b3bee2e, 17d216f and e33ec62. Android passed for b3bee2e and was
  still running on the latter two at review. Daybreak credits exhausted.
- Next reconcile the hosted checks on this head and pending Android
  runs. Test invalidation of an in-flight credit return preview when
  Android locks or membership is revoked. Verify no stale amount or
  submit action survives reopening. Finish the T8 acceptance review
  before T9. Physical sub-ten-second checkout and fluent Swahili review
  remain unverified. New Swahili text is marked needs-review.
