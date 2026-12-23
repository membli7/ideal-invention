"""Fail if a successful scan silently omitted any locked distribution."""

import unittest

from inventory import verify


class CoverageTests(unittest.TestCase):
    def test_missing_or_wrong_version_fails(self):
        for packages in ([], [pkg("x", "2")], [pkg("x", "1", "npm")]):
            with self.subTest(packages=packages), self.assertRaises(ValueError):
                verify({("x", "1")}, packages)

    def test_names_are_normalized(self):
        verify({("sample-lib", "1")}, [pkg("Sample_lib", "1")])


def pkg(name, version, ecosystem="PyPI"):
    return {"package": {"name": name, "version": version, "ecosystem": ecosystem}}
