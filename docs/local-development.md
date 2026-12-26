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

## Client checks

Use the official Flutter 3.50.4 Linux x64 SDK with Dart 3.14.4. Set FLUTTER_ROOT to
the extracted SDK and put its bin directory on PATH. Run make setup, make test and
make check at the repository root. The client uses the pinned pubspec.lock and the
SDK's preloaded archives. If the SDK cache is empty, start from a fresh verified
archive. Generated translations and platform-local properties stay out of Git.
The Android application ID ke.shop.ideal_invention is provisional for development.
Release signing and deployment are deliberately unconfigured.

GitHub Actions downloads the pinned SDK and verifies its digest before starting
an unprivileged network-disabled container. Only the SDK, client and check script
are mounted. The web check builds with locally bundled web resources. A web build
does not establish offline bookkeeping support. Android host files come from the
matching Flutter template. No APK or emulator test is part of this initial check.

## Browser authentication tests

By default no SMS provider is configured. The local server will return 503
on OTP requests. Only development with a migrated, isolated database may use
SHOP_LOCAL_SMS=memory. This captures at most 100 messages in process memory,
never prints codes and has no readback endpoint. The launcher still does not
migrate the local database. Use the isolated database tests for a complete
round trip. The tests inject their own adapter and use Django's client with
CSRF enforcement. The CI role is restricted to the disposable test cluster.

### Android secure storage checks

Make setup and the CI bootstrap use tools/fetch-pub.sh to add public packages
missing from Flutter's preload cache. Use a writable, dedicated copy of the SDK.
The SHA-256 list in tools/pub-archives.sha256 covers only those extra packages.
Update it alongside pubspec.lock after verifying each new archive on pub.dev.
Package resolution, analysis and tests continue offline.

On a clean, disposable Android test install with no existing credentials, run
`flutter test --no-pub integration_test/android_vault_test.dart -d DEVICE_ID`
from client after setup. Use the test device identifier from flutter devices.
The separate integration test exercises the real plugin. The default suite
uses a fake platform channel and requires no credentials or emulator.

### Android process restart check

After setup, start a fresh disposable Android emulator with no previous app
installation. Use its exact serial from adb devices. Run this from the repository
root, replacing the example serial as needed.

```sh
bash tools/test-android.sh emulator-5554
```

The script refuses a physical device or an existing install. It runs the vault
and session suite, then launches the restart test twice on the same emulator.
Flutter 3.50.4 normally stops and uninstalls each integration test app. The first
restart run uses --no-uninstall to stop the process while retaining its synthetic
pair and PIN record. The second requires both records, a remaining budget of four
after one wrong PIN, a locked startup, successful offline unlock and cleanup.
See the pinned SDK's [test flags](https://github.com/flutter/flutter/blob/3.50.4/packages/flutter_tools/lib/src/commands/test.dart)
and [integration test lifecycle](https://github.com/flutter/flutter/blob/3.50.4/packages/flutter_tools/lib/src/test/integration_test_device.dart).

Discard the disposable emulator after testing, including after an interruption.
Do not run these commands on a shopkeeper's phone. A single invocation with
the default stage exercises both halves in one process and cannot show restart
durability. Even a passing two-run check does not simulate an interrupted write,
power loss or low-end hardware performance.
