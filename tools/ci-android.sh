#!/usr/bin/env bash
# Only a disposable standard hosted runner, never a developer's SDK or emulator.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ${GITHUB_REPOSITORY:-} == membli7/ideal-invention && ${GITHUB_REF:-} == refs/heads/main ]]
sdk=${ANDROID_HOME:?}
image='system-images;android-36;default;x86_64'
tools="$sdk/cmdline-tools/latest/bin"
case "$1" in
    install)
        # Never accept new terms or select a preview channel.
        test -s "$sdk/licenses/android-sdk-license"
        test -x "$sdk/platform-tools/adb"
        "$tools/sdkmanager" --install --channel=0 emulator "$image" </dev/null
        grep -Eq '^Pkg.Revision *= *37\.3\.10[[:space:]]*$' "$sdk/emulator/source.properties"
        grep -Eq '^Pkg.Revision *= *2[[:space:]]*$' \
            "$sdk/system-images/android-36/default/x86_64/source.properties"
        "$tools/avdmanager" create avd -n shop_test -k "$image" <<<no
        # The hosted SDK includes adb but does not guarantee it on PATH.
        echo "$sdk/platform-tools" >> "${GITHUB_PATH:?}"
        ;;
    start)
        # Give just the non-root emulator KVM group access. Do not change
        # device permissions. Limit the emulator's network to local ADB.
        test -c /dev/kvm
        test "$(id -u)" != 0
        adb start-server
        sudo -n systemd-run --unit=shop-test-emulator --collect \
            --uid="$(id -u)" --gid=kvm --setenv="HOME=$HOME" \
            --setenv="ANDROID_HOME=$sdk" --property=NoNewPrivileges=yes \
            --property=IPAddressDeny=any --property=IPAddressAllow=localhost \
            --property=RuntimeMaxSec=1800 \
            "$sdk/emulator/emulator" -avd shop_test -port 5554 -no-window \
            -no-snapshot -no-audio -no-boot-anim -gpu swiftshader -accel on
        for _ in {1..90}; do
            systemctl is-active --quiet shop-test-emulator
            if [[ $(adb -s emulator-5554 shell getprop sys.boot_completed 2>/dev/null | tr -d '\r') == 1 ]]; then
                echo "Android boot completed"
                exit 0
            fi
            sleep 2
        done
        echo "Android emulator boot timed out" >&2
        exit 1
        ;;
    *) exit 2 ;;
esac
