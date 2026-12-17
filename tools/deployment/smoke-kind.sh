#!/usr/bin/env bash
# Exercise the stock entrypoint, persistence and /health in a disposable cluster.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
cd "$root"
source "$root/deploy/toolchain.env"
cluster="architectonic-smoke-$$"
context="kind-$cluster"
image="architectonic-kind-smoke:$cluster"
tmp=$(mktemp -d)

cleanup() {
    local result=$?
    if (( result != 0 )); then
        kubectl --context "$context" get pods,pvc -o wide || true
        kubectl --context "$context" logs deployment/architectonic --all-containers || true
    fi
    kind delete cluster --name "$cluster" || true
    rm -rf "$tmp"
}
trap cleanup EXIT
export KUBECONFIG="$tmp/kubeconfig"

base_image=${ARCH_SMOKE_BASE_IMAGE:-architectonic:kind-base}
if [[ -z "${ARCH_SMOKE_BASE_IMAGE:-}" ]]; then
    docker build -t "$base_image" .
fi
cp -a engagements/ENG-ARCH-REPO/architecture-repository "$tmp/model"
docker build -t "$image" -f - "$tmp" <<DOCKERFILE
FROM $base_image
COPY model /opt/demo-model
ENV ARCH_DEMO=true ARCH_IMPORT_GUIDANCE=false ARCH_SEED_ASSURANCE=false \\
    ARCH_SEMANTIC_SEARCH=false ARCH_WARM_VERIFY_CACHE=false
DOCKERFILE

kind create cluster --name "$cluster" --image "kindest/node:v${KUBERNETES_VERSION}@sha256:${KIND_NODE_DIGEST}" --wait 120s
kind load docker-image "$image" --name "$cluster"
helm install architectonic deploy/helm/architectonic --kube-context "$context" \
    --set-string "image.repository=${image%:*},image.tag=${image##*:}" \
    --set-string workspace.engagement.local=/data/engagement \
    --set-string workspace.enterprise.git.url=https://github.com/mbauer83/global-architecture-repository.git \
    --set-string workspace.enterprise.git.branch=main \
    --set-string workspace.enterprise.git.path=/data/enterprise \
    --set 'networkPolicy.git[0].to[0].ipBlock.cidr=0.0.0.0/0' \
    --set 'networkPolicy.git[0].ports[0].protocol=TCP,networkPolicy.git[0].ports[0].port=443' \
    --set image.pullPolicy=Never,backup.enabled=false \
    --set settings.auth.mode=none,settings.backend.allow_remote_without_auth=true \
    --wait --timeout 25m
kubectl --context "$context" exec deployment/architectonic -- curl -fsS http://localhost:8000/health
kubectl --context "$context" exec deployment/architectonic -- test -d /data/engagement/.git
kubectl --context "$context" exec deployment/architectonic -- touch /data/chart-smoke
kubectl --context "$context" rollout restart deployment/architectonic
kubectl --context "$context" rollout status deployment/architectonic --timeout=25m
kubectl --context "$context" exec deployment/architectonic -- test -f /data/chart-smoke
kubectl --context "$context" exec deployment/architectonic -- curl -fsS http://localhost:8000/health
