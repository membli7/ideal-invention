import os
import secrets

import django

os.environ.update(
    DJANGO_SETTINGS_MODULE="config.settings",
    DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
    DJANGO_ALLOWED_HOSTS="testserver",
    POSTGRES_PASSWORD=secrets.token_urlsafe(32),
    REDIS_PASSWORD=secrets.token_hex(32),
)
django.setup()
