from django.core.handlers.asgi import ASGIHandler
from django.test import SimpleTestCase

from config.asgi import application


class LocalApiTests(SimpleTestCase):
    def test_django_entrypoint(self) -> None:
        self.assertIsInstance(application, ASGIHandler)

    async def test_asgi_health(self) -> None:
        response = await self.async_client.get("/health", secure=True)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"status": "ok"})
