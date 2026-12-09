#!/usr/bin/env bash
# Install the pinned Linux amd64 tools for the requested CI job.
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
source "$root/deploy/toolchain.env"
destination=$1
shift
mkdir -p "$destination"
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT

download() {
    curl --fail --silent --show-error --location --retry 3 "$1" --output "$2"
}

github_archive() {
    local project=$1 version=$2 archive=$3
    download "https://github.com/${project}/releases/download/v${version}/${archive}" "$tmp/$archive"
}

for tool in "$@"; do
    case "$tool" in
        helm)
            archive=helm-v${HELM_VERSION}-linux-amd64.tar.gz
            download "https://get.helm.sh/$archive" "$tmp/$archive"
            tar -xzf "$tmp/$archive" -C "$tmp" linux-amd64/helm
            install "$tmp/linux-amd64/helm" "$destination/helm"
            ;;
        kubeconform)
            archive=kubeconform-linux-amd64.tar.gz
            github_archive yannh/kubeconform "$KUBECONFORM_VERSION" "$archive"
            tar -xzf "$tmp/$archive" -C "$tmp" kubeconform
            install "$tmp/kubeconform" "$destination/kubeconform"
            ;;
        kind)
            github_archive kubernetes-sigs/kind "$KIND_VERSION" kind-linux-amd64
            install "$tmp/kind-linux-amd64" "$destination/kind"
            ;;
        kubectl)
            download "https://dl.k8s.io/release/v${KUBERNETES_VERSION}/bin/linux/amd64/kubectl" "$tmp/kubectl"
            install "$tmp/kubectl" "$destination/kubectl"
            ;;
        terraform)
            archive=terraform_${TERRAFORM_VERSION}_linux_amd64.zip
            download "https://releases.hashicorp.com/terraform/${TERRAFORM_VERSION}/$archive" "$tmp/$archive"
            unzip -oq "$tmp/$archive" terraform -d "$tmp"
            install "$tmp/terraform" "$destination/terraform"
            ;;
        tflint)
            archive=tflint_linux_amd64.zip
            github_archive terraform-linters/tflint "$TFLINT_VERSION" "$archive"
            unzip -oq "$tmp/$archive" tflint -d "$tmp"
            install "$tmp/tflint" "$destination/tflint"
            ;;
        *)
            printf 'Unknown deployment tool %s\n' "$tool" >&2
            exit 2
            ;;
    esac
done
