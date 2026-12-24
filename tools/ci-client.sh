#!/usr/bin/env bash
# Fetch a public SDK, then disconnect the client build from all external networks.
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
curl -fsSL --retry 3 --max-time 420 \
    https://storage.googleapis.com/flutter_infra_release/releases/stable/linux/flutter_linux_3.50.4-stable.tar.xz \
    -o "$dir/sdk.tar.xz"
echo "42e2c5ae1fb14b1653570b17d5f7b30d11cc3fb412d03e695ef8150bb8abf468  $dir/sdk.tar.xz" | sha256sum -c -
tar -xf "$dir/sdk.tar.xz" -C "$dir"
FLUTTER_ROOT="$dir/flutter" bash tools/fetch-pub.sh
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" -e HOME=/tmp -e CI=true -e FLUTTER_ROOT=/sdk \
    -e PUB_CACHE=/tmp/pub-cache -v "$dir/flutter:/sdk" -v "$PWD/client:/client" \
    -v "$PWD/tools/client.sh:/check.sh:ro" -w /client \
    buildpack-deps:bookworm-scm@sha256:f72a59dae9cb6862c944362ab93ec2d99cda8d2b8dbbabfb4b0b8a2ae832ebae \
    bash -ec 'export PATH="/sdk/bin:$PATH"; bash /check.sh check'
