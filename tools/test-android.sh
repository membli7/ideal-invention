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
    adb -s "$serial" shell "$@" | tr -d '\r'
}
require_empty() {
    [[ $(device getprop ro.kernel.qemu) == 1 ]] || exit 1
    local packages
    packages=$(device pm list packages ke.shop.ideal_invention)
    if [[ -n "$packages" ]]; then
        echo "Refusing to replace an existing installation." >&2
        exit 1
    fi
}
run_test() {
    flutter --no-version-check test --no-pub -d "$serial" "$@"
}

require_empty
run_test integration_test/android_vault_test.dart
require_empty
run_test integration_test/product_photo_test.dart
require_empty
restart=integration_test/android_restart_test.dart
run_test --no-uninstall --dart-define=RESTART_STAGE=prepare "$restart"
[[ $(device pm list packages ke.shop.ideal_invention) == package:ke.shop.ideal_invention ]]
run_test --dart-define=RESTART_STAGE=verify "$restart"

# Check the final merged APK after all emulator tests. Plugins contribute
# permissions that may not appear in the application source manifest.
"${ANDROID_HOME:?}/cmdline-tools/latest/bin/apkanalyzer" manifest print \
    build/app/outputs/flutter-apk/app-debug.apk | python3 ../tools/check_camera_manifest.py
