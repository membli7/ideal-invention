#!/usr/bin/env bash
# Only a disposable standard hosted runner, never a developer's SDK or emulator.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ${GITHUB_REPOSITORY:-} == membli7/ideal-invention && ${GITHUB_REF:-} == refs/heads/main ]]
sdk=${ANDROID_HOME:?}
image='system-images;android-36;default;x86_64'
tools="$sdk/cmdline-tools/latest/bin"

# avdmanager and the system service can inherit different Android homes.
export ANDROID_SDK_ROOT="$sdk"
export ANDROID_USER_HOME="${RUNNER_TEMP:?}/shop-android"
export ANDROID_EMULATOR_HOME="$ANDROID_USER_HOME"
export ANDROID_AVD_HOME="$ANDROID_USER_HOME/avd"

check_avd() {
    test -s "$ANDROID_AVD_HOME/shop_test.ini"
    test -s "$ANDROID_AVD_HOME/shop_test.avd/config.ini"
    "$sdk/emulator/emulator" -list-avds | grep -Fx shop_test
}

boot_failure() {
    # Classify the failure locally. Never publish raw device logs.
    systemctl show shop-test-emulator -p Result -p ExecMainStatus || true
    local journal
    journal=$(sudo -n journalctl --no-pager -o cat -u shop-test-emulator -n 100) || exit 1
    case "${journal,,}" in
        *"failed at step group"*|*"group credentials"*) echo "KVM group unavailable" ;;
        *"/dev/kvm"*|*"kvm permission"*|*"hardware acceleration"*) echo "Check KVM access" ;;
        *"unknown avd"*) echo "Check AVD registration" ;;
        *"broken avd"*) echo "Check AVD system image" ;;
        *"error while loading shared libraries"*) echo "Missing emulator library" ;;
        *"not enough space"*) echo "Insufficient emulator disk space" ;;
        *"vulkan"*|*"swiftshader"*) echo "Check software rendering" ;;
        *) echo "Unclassified Android boot failure" ;;
    esac
    exit 1
}

case "$1" in
    install)
        # Never accept new terms or select a preview channel.
        test -s "$sdk/licenses/android-sdk-license"
        test -x "$sdk/platform-tools/adb"
        "$tools/sdkmanager" --install --channel=0 emulator "$image" </dev/null
        grep -Eq '^Pkg.Revision *= *37\.3\.10[[:space:]]*$' "$sdk/emulator/source.properties"
        grep -Eq '^Pkg.Revision *= *2[[:space:]]*$' \
            "$sdk/system-images/android-36/default/x86_64/source.properties"
        mkdir -m 700 -p "$ANDROID_AVD_HOME"
        "$tools/avdmanager" create avd -n shop_test -k "$image" -p "$ANDROID_AVD_HOME/shop_test.avd" <<<no
        check_avd
        # The hosted SDK includes adb but does not guarantee it on PATH.
        echo "$sdk/platform-tools" >> "${GITHUB_PATH:?}"
        ;;
    start)
        # Give just the non-root emulator KVM group access. Do not change
        # device permissions. Limit the emulator's network to local ADB.
        test -c /dev/kvm
        test "$(id -u)" != 0
        check_avd
        adb start-server
        sudo -n systemd-run --unit=shop-test-emulator --service-type=exec \
            --uid="$(id -u)" --gid=kvm --setenv="HOME=$HOME" \
            --working-directory="$HOME" --setenv="ANDROID_HOME=$sdk" \
            --setenv="ANDROID_SDK_ROOT=$sdk" --setenv="ANDROID_USER_HOME=$ANDROID_USER_HOME" \
            --setenv="ANDROID_EMULATOR_HOME=$ANDROID_EMULATOR_HOME" \
            --setenv="ANDROID_AVD_HOME=$ANDROID_AVD_HOME" \
            --property=RuntimeDirectory=shop-test-emulator \
            --property=RuntimeDirectoryMode=0700 --setenv=XDG_RUNTIME_DIR=/run/shop-test-emulator \
            --property=NoNewPrivileges=yes \
            --property=IPAddressDeny=any --property=IPAddressAllow=localhost \
            --property=RuntimeMaxSec=1800 \
            "$sdk/emulator/emulator" -avd shop_test -port 5554 -no-window \
            -no-snapshot -no-audio -no-boot-anim -gpu swiftshader -accel on || boot_failure
        for _ in {1..90}; do
            systemctl is-active --quiet shop-test-emulator || boot_failure
            if [[ $(adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') == 1 ]]; then
                echo "Android boot completed"
                exit 0
            fi
            sleep 2
        done
        echo "Android emulator boot timed out" >&2
        boot_failure
        ;;
    *) exit 2 ;;
esac
