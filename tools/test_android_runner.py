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
  "-s emulator-5554 shell ps -A -o NAME")
    if [[ ! -e "$TMPDIR/app" && $(cat "$TMPDIR/calls") == vault ]]; then
      touch "$TMPDIR/probed"
      case $MODE in
        photo_stale) echo NAME; echo init; echo ke.shop.ideal_invention; exit 0 ;;
        photo_slow)
          if [[ ! -f "$TMPDIR/exiting" ]]; then
            touch "$TMPDIR/exiting"
            echo NAME; echo init; echo ke.shop.ideal_invention
            exit 0
          fi
          touch "$TMPDIR/stopped" ;;
        photo_offline) echo "private-device-output" >&2; exit 1 ;;
      esac
    fi
    if [[ $(tail -n 1 "$TMPDIR/calls") == photo ]]; then
      if [[ $MODE == arrived ]]; then touch "$TMPDIR/app"; fi
      if [[ $MODE == unreadable ]]; then touch "$TMPDIR/unreadable"; fi
      if [[ $MODE == broken_ps ]]; then exit 1; fi
      if [[ $MODE == empty_ps ]]; then exit 0; fi
    fi
    echo NAME
    echo init
    if [[ $(tail -n 1 "$TMPDIR/calls") == prepare ]]; then
      if [[ $MODE == vanished ]]; then rm -f "$TMPDIR/app"; fi
      if [[ $MODE == reconnected ]]; then touch "$TMPDIR/reconnected"; fi
    fi
    if [[ $MODE == lingering && -e "$TMPDIR/app" ]]; then
      echo ke.shop.ideal_invention
    elif [[ $MODE == slow_exit && ! -e "$TMPDIR/seen" ]]; then
      touch "$TMPDIR/seen"
      echo ke.shop.ideal_invention
    fi ;;
  *getprop*)
    if [[ -e "$TMPDIR/reconnected" ]]; then echo 0; exit 0; fi
    if [[ -e "$TMPDIR/tried" && ! -e "$TMPDIR/online" && $MODE == *offline* ]]; then
      echo 'adb: device offline' >&2
      exit 1
    fi
    echo 1 ;;
  *packages*)
    if [[ -e "$TMPDIR/unreadable" ]]; then echo private-device-output >&2; exit 1; fi
    if [[ $MODE == lookup_failed && -e "$TMPDIR/probed" ]]; then exit 1; fi
    if test -e "$TMPDIR/app"; then echo package:ke.shop.ideal_invention; fi ;;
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
if [[ $stage == photo && $MODE == photo_slow ]]; then test -e "$TMPDIR/stopped"; fi
if [[ $MODE == authenticated ]]; then
  case " $* " in
    *" --disable-service-auth-codes"*|*" --disable-service-origin-check"*) exit 8 ;;
  esac
  if [[ $stage == prepare || $stage == verify ]]; then
    [[ " $* " == *" --dds "* && " $* " != *" --no-dds "* ]] || exit 7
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
            self.diagnostics = result.stderr
            self.assertNotIn(b"private-device-output", result.stderr + result.stdout)
            return result.returncode, (root / "calls").read_text().splitlines()

    def test_failed_installation_lookup_after_wait_stops_before_photo(self):
        status, calls = self.run_case("lookup_failed", "none")
        self.assertNotEqual(status, 0)
        self.assertEqual(calls, ["vault"])

    def test_photo_waits_for_vault_exit_and_fails_closed_on_bad_device(self):
        for mode in ("photo_stale", "photo_offline"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode, "none")
                self.assertNotEqual(status, 0)
                self.assertEqual(calls, ["vault"])
                self.assertIn(b"Photo preflight failed", self.diagnostics)
        self.assertEqual(
            self.run_case("photo_slow", "none"),
            (0, ["vault", "photo", "prepare", "verify", "apk"]),
        )

    def test_dds_diagnostic_does_not_mislabel_partial_or_assertion_failures(self):
        for mode in ("installed", "partial", "assertion"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode)
                self.assertNotEqual(status, 0)
                self.assertEqual(calls, ["vault", "photo"])
                self.assertEqual(
                    b"DDS startup failed before test execution" in self.diagnostics,
                    mode == "installed",
                )

    def test_recheck_device_and_installation_after_each_process_wait(self):
        for mode in ("arrived", "unreadable", "vanished", "reconnected"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode, "none")
                self.assertNotEqual(status, 0)
                expected = ["vault", "photo"]
                if mode in ("vanished", "reconnected"):
                    expected.append("prepare")
                self.assertEqual(calls, expected)
                self.assertIn(b"Restart preflight failed", self.diagnostics)

    def test_report_which_restart_stage_failed_without_logging_device_data(self):
        for stage in ("prepare", "verify"):
            with self.subTest(stage=stage):
                status, calls = self.run_case("assertion", stage)
                self.assertNotEqual(status, 0)
                self.assertEqual(calls[-1], stage)
                self.assertIn(f"Restart stage failed: {stage}".encode(), self.diagnostics)
                self.assertNotIn(b"DDS startup failed", self.diagnostics)

    def test_restart_uses_authenticated_vm_connection_for_both_stages(self):
        self.assertEqual(
            self.run_case("authenticated", "none"),
            (0, ["vault", "photo", "prepare", "verify", "apk"]),
        )

    def test_restart_requires_a_stopped_process_and_working_device(self):
        for mode in ("broken_ps", "empty_ps", "lingering"):
            with self.subTest(mode=mode):
                status, calls = self.run_case(mode, "none")
                self.assertNotEqual(status, 0)
                self.assertEqual(
                    calls,
                    ["vault", "photo", "prepare"] if mode == "lingering"
                    else ["vault", "photo"],
                )
        self.assertEqual(
            self.run_case("slow_exit", "none"),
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
