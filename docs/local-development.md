# Local development services

This T1 checkpoint starts PostgreSQL and Redis on a trusted local machine with
Docker Compose. Ports 5432 and 6379 bind to loopback. The images are pinned by
manifest digest. The PostgreSQL volume mounts at /var/lib/postgresql for version 19.
Redis is a separate unmodified local service. Both services use named volumes.

Generate fresh local credentials once, at the repository root, before the first start.

```sh
python3 - <<'PY'
import os
import secrets

with open(os.open(".env", os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
    for key in ("POSTGRES_ADMIN_PASSWORD", "POSTGRES_PASSWORD", "REDIS_PASSWORD"):
        print(key, secrets.token_hex(32), sep="=", file=f)
PY
make run
```

Keep .env private and never share rendered Compose configuration. Shell variables
override .env. Use a clean shell without production credentials. Local Docker
administrators can inspect container settings. Stop services with
`docker compose stop`. This retains the volumes. Changing .env alone cannot rotate
an initialized PostgreSQL password. Keep the original values until rotation is planned.

The bootstrap account creates a separate shop_app login. The host Django process
uses POSTGRES_PASSWORD for that login and must never use POSTGRES_ADMIN_PASSWORD.
No migrations run at startup. Schema ownership and application grants belong in the
database isolation work. The API and worker start from the locked Python environment. Use Linux with uv,
Python 3.12, libpq, Docker Compose, Bash 5, OpenSSL and curl. The launcher generates
a temporary TLS certificate and prints a curl command for checking HTTPS from
another terminal. Do not add this certificate to your system trust store.
The API listens only on 127.0.0.1 port 8443 and the JSON-only Celery worker
connects to local Redis. Ctrl+C stops both processes. PostgreSQL and Redis continue
until you stop them. No client is launched by this command.
