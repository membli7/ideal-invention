"""Confirm that OSV actually examined each Python and Dart lock entry."""

import json
import re
import sys
import tomllib
from pathlib import Path

import yaml


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def verify(expected, packages, ecosystem="PyPI"):
    canonical = normalize if ecosystem == "PyPI" else str
    scanned = {
        (canonical(p["name"]), p["version"])
        for entry in packages
        if (p := entry["package"])["ecosystem"] == ecosystem
    }
    if not expected or scanned != expected:
        raise ValueError(f"OSV inventory mismatch: {expected ^ scanned}")


def inventory(path):
    if path.name == "pubspec.lock":
        data = yaml.safe_load(path.read_text())
        return {(name, pkg["version"]) for name, pkg in data["packages"].items()}
    if path.name == "uv.lock":
        data = tomllib.loads(path.read_text())
        return {
            (normalize(p["name"]), p["version"])
            for p in data["package"]
            if p["source"] != {"virtual": "."}
        }
    entries = set()
    for line in path.read_text().splitlines():
        if line.strip() and not line.lstrip().startswith(("#", "--hash=")):
            name, version = line.split()[0].split("==")
            entries.add((normalize(name), version))
    return entries


if __name__ == "__main__":
    results = json.loads(Path(sys.argv[1]).read_text())["results"]
    sources = {Path(r["source"]["path"]).resolve(): r["packages"] for r in results}
    for filename in sys.argv[2:]:
        path = Path(filename)
        expected = inventory(path)
        ecosystem = "Pub" if path.name == "pubspec.lock" else "PyPI"
        verify(expected, sources[path.resolve()], ecosystem)
        print(f"OSV coverage passed for {path} ({len(expected)} entries)")
