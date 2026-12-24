#!/usr/bin/env bash
# Called in server/ with only development credentials.
set -euo pipefail
unset POSTGRES_ADMIN_PASSWORD CELERY_BROKER_URL CELERY_RESULT_BACKEND
export DJANGO_SETTINGS_MODULE=config.settings DJANGO_ALLOWED_HOSTS=localhost,127.0.0.1
export POSTGRES_DB=shop POSTGRES_HOST=127.0.0.1 POSTGRES_USER=shop_app
: "${REDIS_PASSWORD:?Missing local Redis credential}"
: "${POSTGRES_PASSWORD:?Missing local PostgreSQL credential}"
umask 077
DJANGO_SECRET_KEY=$(openssl rand -hex 48)
export DJANGO_SECRET_KEY
tls=$(mktemp -d)
children=()
cleanup() {
    trap - EXIT INT TERM
    for pid in "${children[@]}"; do
        kill "$pid" 2>/dev/null || true
    done
    wait || true
    rm -f "$tls/key.pem" "$tls/cert.pem"
    rmdir "$tls"
}
trap cleanup EXIT
trap 'exit 130' INT TERM
openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj /CN=localhost \
    -addext "subjectAltName=DNS:localhost,IP:127.0.0.1" \
    -out "$tls/cert.pem" -keyout "$tls/key.pem" 2>/dev/null
.venv/bin/uvicorn config.asgi:application --host 127.0.0.1 --port 8443 \
    --no-access-log --no-proxy-headers --lifespan off \
    --ssl-certfile "$tls/cert.pem" --ssl-keyfile "$tls/key.pem" &
children+=("$!")
.venv/bin/celery -A config worker -P solo -c 1 -n shop@localhost \
    --loglevel=WARNING --without-gossip --without-mingle &
children+=("$!")
for attempt in {1..30}; do
    for pid in "${children[@]}"; do kill -0 "$pid"; done
    if curl --noproxy '*' -fs --max-time 2 --cacert "$tls/cert.pem" https://127.0.0.1:8443/health | grep -q '"ok"'; then
        printf 'API ready. Test with curl --cacert %s https://127.0.0.1:8443/health\n' "$tls/cert.pem"
        wait -n
        echo 'A local service stopped unexpectedly' >&2
        exit 1
    fi
    sleep 1
done
echo 'API startup timed out' >&2
exit 1
