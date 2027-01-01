#!/usr/bin/env bash
# A Flutter integration run can uninstall an existing app before Dart starts.
# Use only a newly created disposable emulator, never a personal device.
set -euo pipefail
cd "$(dirname "$0")/../client"
if [[ $# != 1 || ! $1 =~ ^emulator-[0-9]+$ ]]; then
    echo "Specify one disposable Android emulator serial." >&2
    exit 2
fi
serial=$1
device() {
    timeout 10s adb -s "$serial" shell "$@" 2>/dev/null | tr -d '\r'
}
check_installation() {
    local emulator packages
    emulator=$(device getprop ro.kernel.qemu) || return 1
    [[ $emulator == 1 ]] || return 1
    packages=$(device pm list packages ke.shop.ideal_invention) || return 1
    [[ $packages == "$1" ]]
}
require_empty() {
    if ! check_installation ""; then
        echo "Cannot confirm an empty emulator. Refusing to replace an existing installation." >&2
        exit 1
    fi
}
log=$(mktemp)
trap 'rm -f "$log"' EXIT
run_test() {
    flutter --no-version-check test --no-pub -d "$serial" "$@" 2>&1 | tee "$log"
}

# Flutter only traces a failed stopApp. Confirm the old process really
# exited before attaching a new test session. Never print device contents.
wait_stopped() {
    local processes
    for _ in {1..10}; do
        processes=$(timeout 5s adb -s "$serial" shell ps -A -o NAME 2>/dev/null | tr -d '\r') || return 1
        grep -Eq '^[[:space:]]*NAME[[:space:]]*$' <<<"$processes" || return 1
        grep -Eq '^[[:space:]]*init[[:space:]]*$' <<<"$processes" || return 1
        if ! grep -Eq '^[[:space:]]*ke[.]shop[.]ideal_invention([:]|[[:space:]]|$)' <<<"$processes"; then
            return 0
        fi
        sleep 0.2
    done
    echo "Previous test process still running." >&2
    return 1
}

restart=integration_test/android_restart_test.dart
run_group() {
    # A failed preflight must never match output left by an earlier suite.
    : >"$log" || return 1
    if [[ $1 == integration_test/product_photo_test.dart ]]; then
        if ! wait_stopped; then
            echo "Photo preflight failed: cannot confirm vault process exit." >&2
            return 1
        fi
        require_empty
    fi
    if [[ $1 == "$restart" ]]; then
        # Flutter's integration harness subscribes to a DDS-only stream.
        # Recheck the installation after waiting for process exit.
        if ! wait_stopped || ! check_installation ""; then
            echo "Restart preflight failed: prepare" >&2
            return 1
        fi
        if ! run_test --dds --no-uninstall --dart-define=RESTART_STAGE=prepare "$1"; then
            echo "Restart stage failed: prepare" >&2
            return 1
        fi
        local prepared=package:ke.shop.ideal_invention
        if ! check_installation "$prepared" || ! wait_stopped || ! check_installation "$prepared"; then
            echo "Restart preflight failed: verify" >&2
            return 1
        fi
        if ! run_test --dds --dart-define=RESTART_STAGE=verify "$1"; then
            echo "Restart stage failed: verify" >&2
            return 1
        fi
    else
        run_test "$1"
    fi
}

for suite in integration_test/android_vault_test.dart integration_test/product_photo_test.dart "$restart"; do
    require_empty
    if ! run_group "$suite"; then
        # Only retry a DDS failure before test execution. Never remove an
        # installation. Replay both restart stages from a clean device.
        grep -Fxq "Failed to load \"$PWD/$suite\": Failed to start Dart Development Service" "$log" || exit 1
        grep -Eq '(^|[^0-9])0 tests passed, 1 failed[.]$' "$log" || exit 1
        echo "DDS startup failed before test execution: ${suite##*/}" >&2
        # DDS can exit before adb reconnects. Bound the wait on the same serial.
        timeout 30s adb -s "$serial" wait-for-device
        require_empty
        echo "Retrying one clean integration launch after DDS startup failed." >&2
        run_group "$suite"
    fi
done

# Check the final merged APK after all emulator tests. Plugins contribute
# permissions that may not appear in the application source manifest.
"${ANDROID_HOME:?}/cmdline-tools/latest/bin/apkanalyzer" manifest print \
    build/app/outputs/flutter-apk/app-debug.apk | python3 ../tools/check_camera_manifest.py
