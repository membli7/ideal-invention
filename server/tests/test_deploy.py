import pytest
from django.core.management import call_command
from django.core.management.base import SystemCheckError
from django.test import override_settings


def check_deployment() -> None:
    call_command("check", "--deploy", "--fail-level", "WARNING")


def test_production_settings() -> None:
    check_deployment()


def test_deploy_rejects_insecure_settings() -> None:
    with (
        override_settings(SECURE_SSL_REDIRECT=False),
        pytest.raises(SystemCheckError, match=r"security\.W008"),
    ):
        check_deployment()
