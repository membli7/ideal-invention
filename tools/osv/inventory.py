"""Confirm that OSV actually examined each Python lock entry."""

import json
import re
import sys
import tomllib
from pathlib import Path


def normalize(name):
    return re.sub(r"[-_.]+", "-", name).lower()


def verify(expected, packages):
    scanned = {
        (normalize(p["name"]), p["version"])
        for entry in packages
        if (p := entry["package"])["ecosystem"] == "PyPI"
    }
    if not expected or scanned != expected:
        raise ValueError(f"OSV inventory mismatch: {expected ^ scanned}")


def inventory(path):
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
        verify(expected, sources[path.resolve()])
        print(f"OSV coverage passed for {path} ({len(expected)} entries)")
