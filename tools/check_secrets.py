"""Require a working pinned scanner and scan the supplied source tree."""

import hashlib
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
    # A random 48-character sample can fall below the pinned entropy
    # threshold or contain an allowlisted word. Generate a stable fake
    # at runtime and require the real scanner to recognize it every time.
    value = hashlib.sha256(b"ideal-invention synthetic scanner fixture").hexdigest()
    sample.write_text("api_key = " + value[:48])
    if scan(root) != 42:
        raise SystemExit("Scanner failed to detect a synthetic key")
if root.exists():
    raise SystemExit("Temporary scanner fixture was not removed")
print("Synthetic key detected and removed", flush=True)
if scan(Path.cwd()) != 0:
    raise SystemExit("Secret scan failed")
