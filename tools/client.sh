#!/usr/bin/env bash
# Execute in the client directory. The SDK release archive supplies the pub cache.
set -euo pipefail
export FLUTTER_SUPPRESS_ANALYTICS=true DART_SUPPRESS_ANALYTICS=true
if [[ -n "${FLUTTER_ROOT:-}" && -d "$FLUTTER_ROOT/.pub-preload-cache" ]]; then
    dart_sdk="$FLUTTER_ROOT/bin/cache/dart-sdk/bin/dart"
    "$dart_sdk" pub cache preload "$FLUTTER_ROOT"/.pub-preload-cache/*.tar.gz > /dev/null
    "$dart_sdk" pub --directory "$FLUTTER_ROOT/packages/flutter_tools" get --offline > /dev/null
fi
flutter --no-version-check pub get --offline --enforce-lockfile
flutter --no-version-check gen-l10n
# Tests and builds use --no-pub. Confirm setup registered the native plugins.
registrant=android/app/src/main/java/io/flutter/plugins/GeneratedPluginRegistrant.java
for plugin in io.flutter.plugins.camerax.CameraAndroidCameraxPlugin \
              com.it_nomads.fluttersecurestorage.FlutterSecureStoragePlugin \
              dev.flutter.plugins.integration_test.IntegrationTestPlugin; do
    grep -Fq "new $plugin(" "$registrant" || {
        echo "Missing Android plugin registration for $plugin" >&2
        exit 1
    }
done
case "$1" in
    setup) exit 0 ;;
    test) flutter --no-version-check test --no-pub ;;
    check)
        dart format --output=none --set-exit-if-changed lib/main.dart lib/features test integration_test
        flutter --no-version-check analyze --no-pub
        flutter --no-version-check test --no-pub
        flutter --no-version-check build web --no-pub --no-web-resources-cdn
        ;;
    *) exit 2 ;;
esac
