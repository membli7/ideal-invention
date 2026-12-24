import os
import runpy
from pathlib import Path
from unittest.mock import patch

import pytest
from django.core.exceptions import ImproperlyConfigured
from django.test import SimpleTestCase


class ResponsePolicyTests(SimpleTestCase):
    def test_https_policy_on_api_and_error_pages(self) -> None:
        for path, status in [("/health", 200), ("/missing", 404)]:
            with self.subTest(path=path):
                response = self.client.get(
                    path, secure=True, HTTP_ORIGIN="https://other.test"
                )
                self.assertEqual(response.status_code, status)
                self.assertNotIn("Access-Control-Allow-Origin", response)
                self.assertNotIn("Access-Control-Allow-Credentials", response)
                self.assertEqual(response["X-Frame-Options"], "DENY")
                self.assertEqual(response["X-Content-Type-Options"], "nosniff")
                self.assertEqual(response["Referrer-Policy"], "same-origin")
                self.assertIn("max-age=31536000", response["Strict-Transport-Security"])
                self.assertEqual(
                    set(response["Content-Security-Policy"].split("; ")),
                    {
                        "default-src 'none'",
                        "base-uri 'none'",
                        "frame-ancestors 'none'",
                        "form-action 'none'",
                    },
                )

    def test_preflight_grants_no_browser_access(self) -> None:
        response = self.client.options(
            "/health",
            secure=True,
            HTTP_ORIGIN="https://other.test",
            HTTP_ACCESS_CONTROL_REQUEST_METHOD="POST",
        )
        self.assertEqual(response.status_code, 405)
        self.assertNotIn("Access-Control-Allow-Origin", response)
        self.assertNotIn("Access-Control-Allow-Credentials", response)


@pytest.mark.parametrize("name", ["POSTGRES_PASSWORD", "DJANGO_SECRET_KEY"])
@pytest.mark.parametrize("value", ["", "  "])
def test_blank_secrets_fail_during_startup(name: str, value: str) -> None:
    with patch.dict(os.environ, {name: value}), pytest.raises(ImproperlyConfigured):
        runpy.run_path(
            str(Path(__file__).resolve().parents[1] / "config" / "settings.py")
        )
