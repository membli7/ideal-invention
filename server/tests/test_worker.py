import os
from unittest import TestCase

from django.core.exceptions import ImproperlyConfigured

from config.celery import app, broker_url


class WorkerTests(TestCase):
    def test_empty_credentials_rejected(self) -> None:
        with self.assertRaises(ImproperlyConfigured):
            broker_url("")
        with self.assertRaises(ImproperlyConfigured):
            broker_url("  ")

    def test_broker_is_authenticated_local_redis(self) -> None:
        self.assertEqual(app.conf.broker_url, broker_url(os.environ["REDIS_PASSWORD"]))
        self.assertEqual(broker_url("a@b:/"), "redis://:a%40b%3A%2F@127.0.0.1:6379/0")

    def test_json_only_and_no_result_storage(self) -> None:
        self.assertEqual(app.conf.accept_content, ["json"])
        self.assertEqual(app.conf.task_serializer, "json")
        self.assertTrue(app.conf.task_ignore_result)
        self.assertIsNone(app.conf.result_backend)
