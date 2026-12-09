#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
source "$root/deploy/toolchain.env"
chart="$root/deploy/helm/architectonic"
fixture="$root/tools/deployment/helm-test-values.yaml"

helm lint --strict "$chart" -f "$fixture"
helm template architectonic "$chart" -f "$fixture" |
    kubeconform -strict -summary -kubernetes-version "$KUBERNETES_VERSION" -skip ExternalSecret
