"""Django task worker with a loopback-only Redis broker."""

import os
from urllib.parse import quote

from celery import Celery
from django.core.exceptions import ImproperlyConfigured


def broker_url(password: str) -> str:
    if not password.strip():
        raise ImproperlyConfigured("A Redis password is required")
    return f"redis://:{quote(password, safe='')}@127.0.0.1:6379/0"


os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")

app = Celery("shop")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.conf.update(
    broker_url=broker_url(os.environ.get("REDIS_PASSWORD", "")),
    accept_content=["json"],
    task_serializer="json",
    task_ignore_result=True,
    timezone="UTC",
)
app.autodiscover_tasks()
