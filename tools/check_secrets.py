"""Require a working pinned scanner and scan the supplied source tree."""

import secrets
import subprocess
import tempfile
from pathlib import Path


def scan(folder: Path) -> int:
    return subprocess.run(
        ["gitleaks", "dir", "--no-banner", "--redact", "--exit-code", "42", str(folder)]
    ).returncode


version = subprocess.check_output(["gitleaks", "version"], text=True).strip()
if version != "8.30.1":
    raise SystemExit("Install Gitleaks 8.30.1")
with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    sample = root / "example.txt"
    sample.write_text("api_key = " + secrets.token_hex(24))
    if scan(root) != 42:
        raise SystemExit("Scanner failed to detect a synthetic key")
if root.exists():
    raise SystemExit("Temporary scanner fixture was not removed")
print("Synthetic key detected and removed", flush=True)
if scan(Path.cwd()) != 0:
    raise SystemExit("Secret scan failed")
