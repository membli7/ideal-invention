import unittest
from unittest import mock

from offline import LocalAdvisories, audit
from packaging.version import Version
from pip_audit._service import ResolvedDependency


class OfflineAuditTests(unittest.TestCase):
    def setUp(self):
        self.spec = ResolvedDependency("demo", Version("1.0"))
        self.entry = {
            "package": {"ecosystem": "PyPI", "name": "demo", "version": "1.0"}
        }

    def service(self):
        return LocalAdvisories(
            {
                "results": [
                    {"source": {"path": "server/uv.lock"}, "packages": [self.entry]}
                ]
            },
            "server/uv.lock",
        )

    def test_known_distribution(self):
        self.assertEqual(self.service().query(self.spec), (self.spec, []))

    def test_unknown_version_blocks(self):
        self.entry["package"]["version"] = "1.1"
        with self.assertRaises(ValueError):
            self.service().query(self.spec)

    def test_advisory_blocks(self):
        self.entry["vulnerabilities"] = [{"id": "TEST-1"}]
        source = mock.Mock()
        source.collect.return_value = iter([self.spec])
        with self.assertRaisesRegex(ValueError, "TEST-1"):
            audit(source, self.service())

    def test_empty_environment_blocks(self):
        source = mock.Mock()
        source.collect.return_value = iter([])
        with self.assertRaises(ValueError):
            audit(source, self.service())

    def test_other_environments_cannot_supply_missing_evidence(self):
        report = {
            "results": [{"source": {"path": "elsewhere"}, "packages": [self.entry]}]
        }
        with self.assertRaises(ValueError):
            LocalAdvisories(report, "server/uv.lock").query(self.spec)
