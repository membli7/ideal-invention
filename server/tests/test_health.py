import os
import secrets

import django
from django.test import SimpleTestCase

os.environ.update(
    DJANGO_SETTINGS_MODULE="config.settings",
    DJANGO_SECRET_KEY=secrets.token_urlsafe(64),
    DJANGO_ALLOWED_HOSTS="testserver",
    POSTGRES_PASSWORD=secrets.token_urlsafe(32),
)
django.setup()


class HealthTests(SimpleTestCase):
    def test_liveness_needs_no_database_or_login(self):
        response = self.client.get("/health", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertFalse(response.cookies)

    def test_rejects_writes(self):
        self.assertEqual(self.client.post("/health", secure=True).status_code, 405)

    def test_http_redirects(self):
        self.assertEqual(self.client.get("/health").status_code, 301)

    def test_unknown_host(self):
        response = self.client.get("/health", secure=True, HTTP_HOST="invalid.test")
        self.assertEqual(response.status_code, 400)

    def test_no_callback(self):
        self.assertEqual(self.client.get("/callback", secure=True).status_code, 404)
