from django.test import SimpleTestCase


class HealthTests(SimpleTestCase):
    def test_liveness_needs_no_database_or_login(self) -> None:
        response = self.client.get("/health", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
        self.assertFalse(response.cookies)

    def test_rejects_writes(self) -> None:
        self.assertEqual(self.client.post("/health", secure=True).status_code, 405)

    def test_http_redirects(self) -> None:
        self.assertEqual(self.client.get("/health").status_code, 301)

    def test_unknown_host(self) -> None:
        response = self.client.get("/health", secure=True, HTTP_HOST="invalid.test")
        self.assertEqual(response.status_code, 400)

    def test_no_callback(self) -> None:
        self.assertEqual(self.client.get("/callback", secure=True).status_code, 404)
