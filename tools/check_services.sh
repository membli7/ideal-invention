#!/bin/sh
# Use only on an isolated CI runner. Never operate on a developer's volumes.
set -eu
[ "${GITHUB_ACTIONS:-}" = true ] || exit 1
export COMPOSE_PROJECT_NAME="shoptest-${GITHUB_RUN_ID:?}-${GITHUB_RUN_ATTEMPT:?}"
random_value() { python3 -c 'import secrets; print(secrets.token_hex(32))'; }
POSTGRES_ADMIN_PASSWORD=$(random_value)
POSTGRES_PASSWORD=$(random_value)
REDIS_PASSWORD=$(random_value)
export POSTGRES_ADMIN_PASSWORD POSTGRES_PASSWORD REDIS_PASSWORD

docker compose config --quiet
docker compose up -d --wait --wait-timeout 100
for service in postgres redis; do
    uid=$(docker compose exec -T "$service" id -u)
    test "$uid" -gt 0
done
role=$(docker compose exec -T postgres sh -ec '
    export PGPASSWORD="$SHOP_DB_PASSWORD"
    psql -h 127.0.0.1 -U shop_app -d shop -Atqc \
        "SELECT NOT (rolsuper OR rolbypassrls OR rolcreaterole OR rolcreatedb)
         FROM pg_roles WHERE rolname = current_user"
')
test "$role" = t
docker compose exec -T redis sh -ec 'unset REDISCLI_AUTH; redis-cli ping' | grep -q NOAUTH
docker compose exec -T redis redis-cli ping | grep -qx PONG
echo "Non-root services, database role and Redis authentication verified"

# Check actual broker transport on the temporary Redis instance.
unset POSTGRES_ADMIN_PASSWORD
DJANGO_SECRET_KEY=$(random_value)
export DJANGO_SECRET_KEY DJANGO_ALLOWED_HOSTS=localhost
# Separate disposable migration credentials from the runtime login.
CI_DB_PASSWORD=$(random_value)
export CI_DB_PASSWORD
docker compose exec -T -e CI_DB_PASSWORD postgres \
    psql -U postgres -X -v ON_ERROR_STOP=1 -d postgres < infra/ci-test-role.sql
(
    cd server
    export POSTGRES_USER=shop_ci_test POSTGRES_PASSWORD="$CI_DB_PASSWORD"
    export POSTGRES_HOST=127.0.0.1 POSTGRES_DB=postgres
    .venv/bin/python manage.py makemigrations --check --dry-run
    .venv/bin/python manage.py test accounts --verbosity 2
    POSTGRES_DB=shop_scope_test .venv/bin/python manage.py migrate --noinput
)
unset CI_DB_PASSWORD
docker compose exec -T postgres psql -U postgres -X -v ON_ERROR_STOP=1 \
    -d shop_scope_test --single-transaction < infra/ci-shop-fixtures.sql
(
    cd server
    export POSTGRES_HOST=127.0.0.1 POSTGRES_DB=shop_scope_test POSTGRES_USER=shop_app
    export DJANGO_SETTINGS_MODULE=config.settings
    .venv/bin/python -c 'import django, unittest; django.setup(); unittest.main(module=None, argv=["runtime","shops.runtime_checks","shops.http_checks","shops.creation_checks","shops.create_http_checks","audit.http_checks","shops.staff_checks","shops.change_checks","shops.staff_post_checks","catalog.runtime_checks","catalog.creation_checks","catalog.http_checks","catalog.search_checks","catalog.change_checks","catalog.change_http_checks","catalog.preview_checks","catalog.confirm_checks","catalog.photo_checks","catalog.photo_http_checks","purchases.supplier_checks","purchases.supplier_http_checks","purchases.order_checks","purchases.receiving_checks","purchases.reversal_checks","purchases.assignment_checks","purchases.confirmation_checks","purchases.adjustment_checks","purchases.stock_checks","purchases.post_checks","ledger.account_checks","ledger.posting_checks","ledger.http_checks","ledger.sequence_checks","sales.amount_checks","sales.http_checks","sales.snapshot_checks","sales.posting_checks","sales.receipt_checks","sales.return_checks","sales.credit_return_checks","sales.restock_checks","customers.credit_checks","customers.http_checks","sales.credit_checks"], verbosity=2)'
)
cd server
log=$(mktemp)
bash ../tools/run-local.sh >"$log" 2>&1 &
stack=$!
trap 'kill "$stack" 2>/dev/null || true; wait "$stack" || true; rm -f "$log"' EXIT
for attempt in $(seq 1 30); do
    kill -0 "$stack"
    if grep -q '^API ready' "$log" && \
        .venv/bin/celery -A config inspect ping -d shop@localhost --timeout=3 | grep -q pong; then
        echo "Verified local HTTPS health response and Celery through Redis"
        exit 0
    fi
    sleep 1
done
echo "Local HTTPS or Celery health check timed out" >&2
exit 1
