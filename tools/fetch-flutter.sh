#!/usr/bin/env bash
# Called from the repository root with an empty temporary directory.
set -euo pipefail
dir=${1:?missing destination}
curl -fsSL --retry 3 --max-time 420 \
    https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_3.50.4-stable.tar.xz \
    -o "$dir/sdk.tar.xz"
echo "42e2c5ae1fb14b1653570b17d5f7b30d11cc3fb412d03e695ef8150bb8abf468  $dir/sdk.tar.xz" | sha256sum -c -
tar -xf "$dir/sdk.tar.xz" -C "$dir"
FLUTTER_ROOT="$dir/flutter" bash tools/fetch-pub.sh
