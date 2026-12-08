#!/bin/sh
set -eu

snapshot() {
    claim=$1
    snapshot_name=$(kubectl create -o name -f - <<MANIFEST
apiVersion: snapshot.storage.k8s.io/v1
kind: VolumeSnapshot
metadata:
  generateName: ${RELEASE_NAME}-
  labels:
    app.kubernetes.io/instance: ${RELEASE_NAME}
    app.kubernetes.io/managed-by: architectonic-backup
    architectonic.io/backup-set: ${JOB_NAME}
spec:
  source:
    persistentVolumeClaimName: ${claim}
${snapshot_class}
MANIFEST
)
    kubectl wait --for=jsonpath='{.status.readyToUse}'=true --timeout="${SNAPSHOT_TIMEOUT}s" "$snapshot_name"
}

snapshot_class=""
if [ -n "$SNAPSHOT_CLASS" ]; then
    snapshot_class="  volumeSnapshotClassName: $SNAPSHOT_CLASS"
fi

# On upgrade, back up the claims the old deployment actually used.
data=$(kubectl get deployment "$RELEASE_NAME" -o \
    'jsonpath={.spec.template.spec.volumes[?(@.name=="data")].persistentVolumeClaim.claimName}')
assurance=$(kubectl get deployment "$RELEASE_NAME" -o \
    'jsonpath={.spec.template.spec.volumes[?(@.name=="assurance")].persistentVolumeClaim.claimName}')
if [ -z "$data" ]; then
    echo "The current deployment has no data claim to snapshot" >&2
    exit 1
fi

snapshot "$data"
if [ -n "$assurance" ] && [ "$assurance" != "$data" ]; then
    snapshot "$assurance"
fi
