#!/usr/bin/env bash
set -euo pipefail

root=$(cd "$(dirname "$0")/../.." && pwd)
directory="$root/deploy/terraform"
terraform -chdir="$directory" fmt -check -recursive

# Validate the actual modules through both roots of the worked example.
# No backend, cloud credentials, cluster, plan or apply is needed.
for stage in foundation application; do
    example="$directory/examples/aks/$stage"
    terraform -chdir="$example" init -backend=false -input=false -lockfile=readonly
    terraform -chdir="$example" validate
done
tflint --chdir="$directory" --recursive
