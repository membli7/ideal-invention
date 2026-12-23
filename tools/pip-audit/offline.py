"""Audit installed versions with pip-audit and OSV-Scanner's local results."""

import json
import sys
from pathlib import Path

from packaging.utils import canonicalize_name
from packaging.version import Version
from pip_audit._audit import Auditor
from pip_audit._dependency_source.pip import PipSource
from pip_audit._service import VulnerabilityResult, VulnerabilityService


class LocalAdvisories(VulnerabilityService):
    def __init__(self, report, lock):
        self.matches = {}
        for result in report["results"]:
            if Path(result["source"]["path"]).resolve() != Path(lock).resolve():
                continue
            for entry in result["packages"]:
                pkg = entry["package"]
                if pkg["ecosystem"] != "PyPI":
                    continue
                key = canonicalize_name(pkg["name"]), Version(pkg["version"])
                matches = self.matches.setdefault(key, [])
                for advisory in entry.get("vulnerabilities", []):
                    matches.append(
                        VulnerabilityResult(
                            id=advisory["id"],
                            description=advisory.get("summary", ""),
                            fix_versions=[],
                            aliases=set(advisory.get("aliases", [])),
                        )
                    )

    def query(self, spec):
        if spec.is_skipped():
            raise ValueError(f"Unresolved package: {spec.name}")
        key = spec.canonical_name, spec.version
        if key not in self.matches:
            raise ValueError(f"No local OSV evidence for {spec.name} {spec.version}")
        return spec, self.matches[key]


def audit(source, service):
    count = 0
    for spec, findings in Auditor(service).audit(source):
        count += 1
        if findings:
            ids = ", ".join(v.id for v in findings)
            raise ValueError(f"{spec.name} {spec.version}: {ids}")
    if count == 0:
        raise ValueError("No installed packages found")
    return count


if __name__ == "__main__":
    report = json.loads(Path(sys.argv[1]).read_text())
    for lock, directory in [
        (
            "server/uv.lock",
            next(Path("server/.venv/lib").glob("python*/site-packages")),
        ),
        ("tools/semgrep/requirements.txt", Path("tools/semgrep/.native")),
        (
            "tools/pip-audit/requirements.txt",
            Path("tools/pip-audit/.venv/lib/python3.12/site-packages"),
        ),
    ]:
        service = LocalAdvisories(report, lock)
        total = audit(PipSource(paths=[directory.resolve(strict=True)]), service)
        print(f"pip-audit passed for {directory} ({total} installed distributions)")
