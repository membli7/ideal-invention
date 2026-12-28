#!/usr/bin/env bash
# Add the locked public archives missing from the verified Linux SDK.
set -euo pipefail
cache="${FLUTTER_ROOT:?Set FLUTTER_ROOT}/.pub-preload-cache"
test -d "$cache"
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
while read -r digest name; do
    [[ $digest =~ ^[a-f0-9]{64}$ && $name =~ ^[a-z0-9_]+-[0-9]+[.][0-9]+[.][0-9]+([+][0-9]+)?\.tar\.gz$ ]] || exit 1
    curl -fsSL --retry 3 --max-time 90 "https://pub.dev/api/archives/${name//+/%2B}" -o "$work/$name"
    echo "$digest  $work/$name" | sha256sum -c -
    cp "$work/$name" "$cache/$name"
done < "$(dirname "$0")/pub-archives.sha256"
