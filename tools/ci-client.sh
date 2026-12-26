#!/usr/bin/env bash
# Fetch a public SDK, then disconnect the client build from all external networks.
set -euo pipefail
dir=$(mktemp -d)
trap 'rm -rf "$dir"' EXIT
bash tools/fetch-flutter.sh "$dir"
docker run --rm --network none --cap-drop ALL --security-opt no-new-privileges \
    --user "$(id -u):$(id -g)" -e HOME=/tmp -e CI=true -e FLUTTER_ROOT=/sdk \
    -e PUB_CACHE=/tmp/pub-cache -v "$dir/flutter:/sdk" -v "$PWD/client:/client" \
    -v "$PWD/tools/client.sh:/check.sh:ro" -w /client \
    buildpack-deps:bookworm-scm@sha256:f72a59dae9cb6862c944362ab93ec2d99cda8d2b8dbbabfb4b0b8a2ae832ebae \
    bash -ec 'export PATH="/sdk/bin:$PATH"; bash /check.sh check'
