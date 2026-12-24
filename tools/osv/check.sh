#!/bin/sh
set -eu

# Fetch only public tools and the complete PyPI and Pub advisory datasets. Never upload a lock.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
scanner="$work/osv-scanner"
digest=57f5f728d1d2e5fe74c38e9e900d3ce707316b206360cfc3a798eb997d183b1f
curl -fsSL --retry 3 --max-time 180 \
  https://github.com/google/osv-scanner/releases/download/v2.8.1/osv-scanner_linux_amd64 \
  -o "$scanner"
echo "$digest  $scanner" | sha256sum -c -
chmod 700 "$scanner"

export OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY="$work/db"
for ecosystem in PyPI Pub; do
  db="$work/db/osv-scalibr/$ecosystem"
  mkdir -p "$db"
  curl -fsSL --retry 3 --max-time 180 \
    "https://osv-vulnerabilities.storage.googleapis.com/$ecosystem/all.zip" -o "$db/all.zip"
done

# Prove the local matcher is working without installing the advisory fixture.
printf 'wcmatch==8.5.2\n' > "$work/requirements.txt"
status=0
"$scanner" scan source --offline -L "$work/requirements.txt" --format json > "$work/probe.json" || status=$?
if [ "$status" != 1 ] || ! grep -q '"vulnerabilities"' "$work/probe.json"; then
  echo 'OSV failed the known advisory check' >&2
  exit 1
fi
echo 'OSV advisory detection passed'

status=0
"$scanner" scan source --offline --all-packages --format json \
  -L client/pubspec.lock -L server/uv.lock -L tools/semgrep/requirements.txt -L tools/pip-audit/requirements.txt > "$work/report.json" || status=$?
if [ "$status" != 0 ]; then
  python3 - "$work/report.json" <<'PY'
import json
import sys

with open(sys.argv[1]) as report:
    for result in json.load(report)["results"]:
        for entry in result["packages"]:
            for advisory in entry.get("vulnerabilities", []):
                print(entry["package"]["name"], entry["package"]["version"], advisory["id"])
PY
  exit "$status"
fi
server/.venv/bin/python tools/osv/inventory.py "$work/report.json" client/pubspec.lock server/uv.lock tools/semgrep/requirements.txt tools/pip-audit/requirements.txt
PIP_DISABLE_PIP_VERSION_CHECK=1 PIP_NO_INDEX=1 \
  tools/pip-audit/.venv/bin/python tools/pip-audit/offline.py "$work/report.json"
