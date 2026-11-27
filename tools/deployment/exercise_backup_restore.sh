#!/usr/bin/env sh
# ─────────────────────────────────────────────────────────────────────────────
# Exercise the documented backup and restore on a real container, end to end.
#
#   tools/deployment/exercise_backup_restore.sh [image-tag]
#
# Builds nothing: it runs the image architectonic:<image-tag> (default: local, the
# tag `docker compose build` gives it) as the shipped docker-compose.yml runs it —
# read-only root filesystem, secrets as files, assurance on with the SQLCipher
# store — in two throwaway compose projects:
#
#   A  starts on fresh volumes, seeded with the bundled self-describing model and
#      its assurance analysis, and is backed up with docker/backup-volumes.sh;
#   B  is a fresh project whose volumes are restored from that backup, started,
#      and compared with A: the same engagement commit, the same repository
#      statistics over REST, and the assurance store open with the same content.
#
# Needs Docker, and the network once per project for the demo enterprise
# repository the workspace declares. Both projects and their volumes are removed
# at the end, whatever the outcome; KEEP=1 keeps them for inspection.
# ─────────────────────────────────────────────────────────────────────────────
set -eu

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
TAG="${1:-local}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/arch-restore-exercise.XXXXXX")"
PORT_A="${PORT_A:-18471}"
PORT_B="${PORT_B:-18472}"
PROJECT_A="arch-restore-exercise-a"
PROJECT_B="arch-restore-exercise-b"
# One master password for both: the vault restored into B was sealed with A's.
MASTER_PASSWORD="exercise-only-$(date +%s)"

log() { printf '[exercise] %s\n' "$*" >&2; }
fail() { log "FAIL: $*"; exit 1; }

compose() {
    project="$1"; shift
    docker compose -p "$project" --project-directory "$WORK/$project" "$@"
}

cleanup() {
    if [ "${KEEP:-0}" = "1" ]; then
        log "KEEP=1: leaving $PROJECT_A, $PROJECT_B and $WORK in place"
        return
    fi
    for project in "$PROJECT_A" "$PROJECT_B"; do
        [ -d "$WORK/$project" ] && compose "$project" down -v --remove-orphans >/dev/null 2>&1 || true
    done
    rm -rf "$WORK"
}
trap cleanup EXIT
trap 'exit 130' INT TERM HUP

# One deployment directory as an operator would have it: the shipped compose file, an
# .env, a workspace declaration and a secrets directory. The override adds only the
# bundled model, from which the entrypoint's demo step seeds a fresh engagement.
prepare() {
    project="$1"; port="$2"; dir="$WORK/$project"
    mkdir -p "$dir/secrets" "$dir/docker"
    cp "$ROOT/docker-compose.yml" "$dir/docker-compose.yml"
    cp "$ROOT/docker/Caddyfile" "$dir/docker/Caddyfile"
    # Readable by the container's uid, which does not own this throwaway file.
    printf '%s\n' "$MASTER_PASSWORD" > "$dir/secrets/assurance-master-password"
    chmod 0444 "$dir/secrets/assurance-master-password"
    cat > "$dir/.env" <<EOF
ARCH_IMAGE_TAG=$TAG
ARCH_APP_BIND=127.0.0.1
ARCH_APP_PORT=$port
ARCH_ALLOWED_HOSTS=localhost:*
ARCH_WORKSPACE_FILE=./arch-workspace.yaml
ARCH_GIT_HTTPS_TOKEN_FILE=
ARCH_ENABLE_ASSURANCE=true
ARCH_ASSURANCE_MASTER_PASSWORD_FILE=/run/secrets/assurance-master-password
ARCH_MAX_CLASSIFICATION=TLP:RED
ARCH_DEMO=true
ARCH_IMPORT_GUIDANCE=false
ARCH_SEMANTIC_SEARCH=false
ARCH_WARM_VERIFY_CACHE=false
EOF
    # The demo's declaration: the engagement seeded from the bundled model, the public
    # demo repository as the enterprise tier.
    cp "$ROOT/arch-workspace.demo.yaml" "$dir/arch-workspace.yaml"
    cat > "$dir/docker-compose.override.yml" <<EOF
services:
  app:
    volumes:
      - $ROOT/engagements/ENG-ARCH-REPO/architecture-repository:/opt/demo-model:ro
EOF
}

# Every wait is bounded. A request gets --max-time, because a published port whose
# container is restarting is accepted by Docker's proxy and then never answered: an
# unbounded curl there waits forever. Every start runs `arch-repair upgrade` over the
# bundled model before the backend listens, which takes minutes on this machine; a
# first start also clones the enterprise tier and seeds the store.
FIRST_START_SECONDS="${FIRST_START_SECONDS:-420}"
START_SECONDS="${START_SECONDS:-300}"

get() { curl -fsS --max-time 30 "$@"; }

wait_healthy() {
    project="$1"; port="$2"; budget="$3"
    deadline=$(( $(date +%s) + budget ))
    until curl -fsS --max-time 5 "http://127.0.0.1:$port/health" >/dev/null 2>&1; do
        if [ "$(date +%s)" -ge "$deadline" ]; then
            log "$project did not answer /health within $budget s; its log follows"
            compose "$project" logs --no-color --tail 80 app >&2 || true
            fail "$project did not become healthy"
        fi
        sleep 3
    done
}

# What must survive: the engagement's commit, a repository read, and the assurance store's
# state and content. Volatile fields (timestamps, timings) are not part of it.
observe() {
    project="$1"; port="$2"
    head="$(compose "$project" exec -T app git -C /data/engagement rev-parse HEAD)"
    stats="$(get "http://127.0.0.1:$port/api/stats")"
    store="$(get "http://127.0.0.1:$port/api/assurance/status")"
    assurance="$(get "http://127.0.0.1:$port/api/assurance/stats")"
    python3 - "$head" "$stats" "$store" "$assurance" <<'PY'
import json, sys
head, stats, store, assurance = sys.argv[1:]
store = json.loads(store)
print(json.dumps({
    "engagement_head": head.strip(),
    "repository_stats": json.loads(stats),
    "assurance_status": {key: store.get(key) for key in ("status", "unlocked", "locked", "open") if key in store},
    "assurance_stats": json.loads(assurance),
}, sort_keys=True, indent=1))
PY
}

log "Image: architectonic:$TAG"
docker image inspect "architectonic:$TAG" >/dev/null 2>&1 || fail "no image architectonic:$TAG; build it first"

log "A: fresh volumes, seeded"
prepare "$PROJECT_A" "$PORT_A"
compose "$PROJECT_A" up -d --no-build app >/dev/null
wait_healthy "$PROJECT_A" "$PORT_A" "$FIRST_START_SECONDS"
# A restart first: a deployment that cannot start a second time cannot be restored either,
# and the two failures look the same from the outside.
log "A: restart"
compose "$PROJECT_A" restart app >/dev/null
wait_healthy "$PROJECT_A" "$PORT_A" "$START_SECONDS"
observe "$PROJECT_A" "$PORT_A" > "$WORK/a.json"
log "A observed: $(python3 -c 'import json,sys; d=json.load(open(sys.argv[1])); print(d["engagement_head"][:12], d["assurance_status"])' "$WORK/a.json")"

log "A: backup"
(cd "$WORK/$PROJECT_A" && COMPOSE="docker compose -p $PROJECT_A" "$ROOT/docker/backup-volumes.sh" backup "$WORK/backup")
ls -l "$WORK/backup" >&2
compose "$PROJECT_A" down >/dev/null

log "B: fresh project, restored from the backup"
prepare "$PROJECT_B" "$PORT_B"
(cd "$WORK/$PROJECT_B" && COMPOSE="docker compose -p $PROJECT_B" "$ROOT/docker/backup-volumes.sh" restore "$WORK/backup")
compose "$PROJECT_B" up -d --no-build app >/dev/null
wait_healthy "$PROJECT_B" "$PORT_B" "$START_SECONDS"
observe "$PROJECT_B" "$PORT_B" > "$WORK/b.json"

if ! diff -u "$WORK/a.json" "$WORK/b.json" >&2; then
    fail "the restored deployment differs from the one backed up (diff above)"
fi
python3 - "$WORK/b.json" <<'PY' || fail "the restored deployment does not hold what it should"
import json, sys
observed = json.load(open(sys.argv[1]))
assert observed["engagement_head"], "no engagement commit"
assert observed["repository_stats"], "no repository statistics"
assert observed["assurance_stats"], "no assurance statistics"
PY
log "PASS: restored into a fresh project; repository and assurance store open with the backed-up content"
cat "$WORK/b.json"
