"""Exercise the disposable emulator runner without a device or network."""

import subprocess
import tempfile
import unittest
from pathlib import Path

RUNNER = Path(__file__).with_name("test-android.sh").resolve()


class AndroidRunner(unittest.TestCase):
    def run_case(self, mode, stage="photo"):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            sdk = root / "cmdline-tools/latest/bin"
            sdk.mkdir(parents=True)
            commands = {
                root / "adb": """
case "$*" in
  "-s emulator-5554 wait-for-device")
    test -f "$TMPDIR/tried" || exit 8
    if [[ $MODE == unreachable ]]; then exit 1; fi
    touch "$TMPDIR/online" ;;
  *getprop*)
    if [[ -e "$TMPDIR/tried" && ! -e "$TMPDIR/online" && $MODE == *offline* ]]; then
      echo 'adb: device offline' >&2
      exit 1
    fi
    echo 1 ;;
  *packages*) if test -e "$TMPDIR/app"; then echo package:ke.shop.ideal_invention; fi ;;
  *) exit 9 ;;
esac""",
                root / "flutter": """
case "$*" in
  *vault*) stage=vault ;;
  *photo*) stage=photo ;;
  *prepare*) stage=prepare ;;
  *verify*) stage=verify ;;
  *) exit 9 ;;
esac
echo "$stage" >> "$TMPDIR/calls"
if [[ $MODE == direct ]]; then
  case " $* " in
    *" --disable-service-auth-codes"*|*" --disable-service-origin-check"*) exit 8 ;;
  esac
  if [[ $stage == prepare || $stage == verify ]]; then
    [[ " $* " == *" --no-dds "* ]] || exit 7
  fi
fi
if [[ $stage == prepare ]]; then touch "$TMPDIR/app"; fi
if [[ $stage == verify ]]; then test -e "$TMPDIR/app"; rm "$TMPDIR/app"; fi
if [[ $stage == "$STAGE" && ( ! -e "$TMPDIR/tried" || $MODE == twice ) ]]; then
  touch "$TMPDIR/tried"
  if [[ $MODE == assertion ]]; then echo 'Expected true'; exit 1; fi
  if [[ $MODE == *installed* ]]; then touch "$TMPDIR/app"; fi
  echo "Failed to load \\"$PWD/${!#}\\": Failed to start Dart Development Service"
  if [[ $MODE == partial ]]; then echo '10 tests passed, 1 failed.'
  else echo '0 tests passed, 1 failed.'; fi
  exit 1
fi""",
                sdk / "apkanalyzer": """
echo apk >> "$TMPDIR/calls"
sed '/tools:node="remove"/d' android/app/src/main/AndroidManifest.xml""",
            }
            for script, body in commands.items():
                script.write_text("#!/bin/bash\nset -eu\n" + body)
                script.chmod(0o700)
            env = {
                "PATH": f"{tmp}:/usr/bin:/bin",
                "TMPDIR": tmp,
                "ANDROID_HOME": tmp,
                "MODE": mode,
                "STAGE": stage,
            }
            result = subprocess.run(
                ["bash", str(RUNNER), "emulator-5554"],
                env=env,
                check=False,
                capture_output=True,
                timeout=10,
            )
            return result.returncode, (root / "calls").read_text().splitlines()

    def test_restart_uses_authenticated_vm_connection_for_both_stages(self):
        self.assertEqual(
            self.run_case("direct", "none"),
            (0, ["vault", "photo", "prepare", "verify", "apk"]),
        )

    def test_retry_only_a_clean_startup_failure(self):
        self.assertEqual(
            self.run_case("startup"),
            (0, ["vault", "photo", "photo", "prepare", "verify", "apk"]),
        )
        self.assertEqual(
            self.run_case("startup", "verify"),
            (0, ["vault", "photo", "prepare", "verify", "prepare", "verify", "apk"]),
        )

    def test_never_retry_assertion_partial_suite_or_installed_app(self):
        for mode in ("assertion", "partial", "installed"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode)
                self.assertNotEqual(status, 0)
                self.assertEqual(calls, ["vault", "photo"])

    def test_wait_for_same_emulator_before_retry_and_recheck_installation(self):
        self.assertEqual(
            self.run_case("offline"),
            (0, ["vault", "photo", "photo", "prepare", "verify", "apk"]),
        )
        for mode in ("unreachable", "offline_installed"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode)
                self.assertNotEqual(status, 0)
                self.assertEqual(calls, ["vault", "photo"])

    def test_second_failure_stops_build(self):
        status, calls = self.run_case("twice")
        self.assertNotEqual(status, 0)
        self.assertEqual(calls, ["vault", "photo", "photo"])


if __name__ == "__main__":
    unittest.main()
