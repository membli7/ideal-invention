"""Fail if a successful scan silently omitted any locked distribution."""

import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from inventory import inventory, verify


class CoverageTests(unittest.TestCase):
    def test_missing_or_wrong_version_fails(self):
        for packages in ([], [pkg("x", "2")], [pkg("x", "1", "npm")]):
            with self.subTest(packages=packages), self.assertRaises(ValueError):
                verify({("x", "1")}, packages)

    def test_names_are_normalized(self):
        verify({("sample-lib", "1")}, [pkg("Sample_lib", "1")])


def pkg(name, version, ecosystem="PyPI"):
    return {"package": {"name": name, "version": version, "ecosystem": ecosystem}}


class PubCoverageTests(unittest.TestCase):
    def test_include_sdk_and_hosted_versions(self):
        with TemporaryDirectory() as root:
            lock = Path(root) / "pubspec.lock"
            lock.write_text(
                'packages:\n  some_lib: {source: hosted, version: "1.2.3"}\n'
                '  flutter: {source: sdk, version: "0.0.0"}\n'
            )
            self.assertEqual(
                inventory(lock), {("some_lib", "1.2.3"), ("flutter", "0.0.0")}
            )

    def test_pub_names_and_ecosystem_are_exact(self):
        expected = {("some_lib", "1")}
        verify(expected, [pkg("some_lib", "1", "Pub")], "Pub")
        for packages in ([], [pkg("some-lib", "1", "Pub")], [pkg("some_lib", "1")]):
            with self.subTest(packages=packages), self.assertRaises(ValueError):
                verify(expected, packages, "Pub")
