#!/usr/bin/env sh
# ─────────────────────────────────────────────────────────────────────────────
# Back up and restore the app container's state, one item per kind of state.
#
#   docker/backup-volumes.sh backup  <directory>
#   docker/backup-volumes.sh restore <directory>
#
# Run it from the directory that holds docker-compose.yml and .env. To address
# another project or file, set COMPOSE, e.g.
#   COMPOSE="docker compose -p arch-staging -f /srv/arch/docker-compose.yml"
#
# Backup runs while the deployment serves. Each item is taken the way that is
# consistent for it:
#
#   identity/             the identity store, the decision log and the policy
#                         store, by `arch-identity backup` (SQLite's online
#                         backup). Only where the deployment has accounts.
#   assurance-store.db    the encrypted assurance store, by `arch-assurance
#                         backup` (SQLite's online backup, still encrypted). Only
#                         where the SQLCipher store exists.
#   <volume>.tar.gz       every other volume, archived while the app (and Caddy)
#                         is paused, so each is one moment of the files: the git
#                         checkouts, the revocation journal, the credential vault
#                         and git/ssh state, the runtime state, Caddy's CA.
#
# The databases are never archived as files: they keep their newest commits in
# a write-ahead log beside them, and a copy of the files taken while the
# backend writes can miss them or tear.
#
# Restore refuses while either service is running. It empties each volume that
# has an item in <directory> and puts the item back, then runs
# `arch-identity restore`, which applies the revocations recorded since the
# backup and ends every session and token. The revocation journal is restored
# only into an empty volume: a journal that survived holds revocations made
# after the backup, which an older copy would undo. Start the deployment
# afterwards with `docker compose up -d`.
#
# Every item is written and read by the image of the service that mounts the
# volume, as that service's user, through stdin and stdout: no helper image, and
# the host directory needs no particular owner.
#
# What is NOT in a backup, on purpose:
#   * the secrets (./secrets), the identity pepper among them: keep them apart.
#     The assurance vault in arch-home opens only with the master password, and
#     sessions and tokens verify only with the pepper;
#   * the artifact index: it is held in memory and rebuilt on every start;
#   * arch-models: the embedding model, downloaded again on the next start that
#     needs it;
#   * caddy-config: Caddy's autosaved configuration, written again on start.
# caddy-data holds Caddy's internal CA and certificates; without it, clients have
# to trust a new root after a restore.
# arch-data holds the git checkouts in cleartext. Store the backups where only
# the people who may read the engagements can read them.
# ─────────────────────────────────────────────────────────────────────────────
set -eu

COMPOSE="${COMPOSE:-docker compose}"

# service:volume:mount — the volumes archived as files (docker-compose.yml).
FILE_VOLUMES="
app:arch-state:/app/.arch
app:arch-data:/data
app:arch-identity-journal:/app/.arch-identity-journal
app:arch-home:/home/arch
caddy:caddy-data:/data
"
# service:volume:mount — the volumes holding databases, taken by the product's own backup below.
# Declared so that every volume is named in one list or the other, which
# tests/architecture/test_the_container_deployment_is_hardened.py holds.
# shellcheck disable=SC2034
DATABASE_VOLUMES="
app:arch-identity:/app/.arch-identity
app:arch-assurance:/app/.arch-assurance
"
# Restored only into an empty volume: it holds what happened after the backup.
KEPT_WHEN_PRESENT="arch-identity-journal"
SERVICES="app caddy"

# Asked of the product, so the script and the backend cannot disagree about where things are. The
# two questions exit 0 for yes and 3 for no; any other status is a failure to answer, and stops here.
NO=3
HAS_ACCOUNTS='import sys; from src.config.auth_settings import auth_settings; sys.exit(0 if auth_settings().required else 3)'
IDENTITY_DIR='from pathlib import Path; from src.config.auth_settings import auth_settings; from src.infrastructure.identity.deployment import identity_paths; print(identity_paths(auth_settings(), Path.cwd())[0].parent)'
ASSURANCE_DB='import sys; from src.infrastructure.deployment.layout import resolve_manifest as r; m = r(); p = m.assurance_db_path.path; print(p); sys.exit(0 if m.assurance_enabled and m.store_backend == "sqlcipher" else 3)'

log() { printf '[backup-volumes] %s\n' "$*" >&2; }

usage() {
    log "usage: $0 backup|restore <directory>"
    exit 2
}

running() {
    # shellcheck disable=SC2086
    [ -n "$($COMPOSE ps --status running -q "$1" 2>/dev/null)" ]
}

# The fields of one volume entry.
service_of() { printf '%s' "${1%%:*}"; }
volume_of() { rest="${1#*:}"; printf '%s' "${rest%%:*}"; }
mount_of() { rest="${1#*:}"; printf '%s' "${rest#*:}"; }

# A command in the app's image against the live settings document: in the running container when
# there is one, otherwise in a one-off container that derives the document as the entrypoint does.
in_app() {
    if running app; then
        # shellcheck disable=SC2086
        $COMPOSE exec -T app "$@"
    else
        # shellcheck disable=SC2086
        $COMPOSE run --rm --no-deps -T --entrypoint with-live-settings app "$@"
    fi
}

# Whether the product answers yes (0) or no ($NO); any other answer stops the script.
asked() {
    answer=0
    in_app python -c "$1" >/dev/null || answer=$?
    case "$answer" in
        0) return 0 ;;
        "$NO") return 1 ;;
        *) log "ERROR: the app could not answer (exit $answer); see the output above"; exit 1 ;;
    esac
}

back_up_identity() {
    target="$1"
    if ! asked "$HAS_ACCOUNTS"; then
        log "No identity store: auth.mode is not required"
        return
    fi
    log "Copying the identity store, decision log and policy store (arch-identity backup)"
    mkdir -p "$target/identity"
    # shellcheck disable=SC2016
    in_app sh -c 'd="$(mktemp -d)" && arch-identity backup --to "$d/identity" >&2 \
        && tar -cf - -C "$d/identity" . ; status=$?; rm -rf "$d"; exit $status' | tar -xf - -C "$target/identity"
}

back_up_assurance() {
    target="$1"
    if ! asked "$ASSURANCE_DB"; then
        log "No SQLCipher assurance store in this deployment"
        return
    fi
    log "Copying the assurance store (arch-assurance backup)"
    # shellcheck disable=SC2016
    in_app sh -c 'd="$(mktemp -d)" && arch-assurance backup --backup-path "$d/store.db" >&2 \
        && cat "$d/store.db"; status=$?; rm -rf "$d"; exit $status' > "$target/assurance-store.db"
}

paused=""
resume() {
    for service in $paused; do
        log "Resuming $service"
        # shellcheck disable=SC2086
        $COMPOSE unpause "$service" >/dev/null || log "WARNING: could not resume $service"
    done
    paused=""
}

back_up_files() {
    target="$1"
    trap resume EXIT
    trap 'exit 130' INT TERM HUP
    for service in $SERVICES; do
        if running "$service"; then
            log "Pausing $service while its files are archived"
            # shellcheck disable=SC2086
            $COMPOSE pause "$service" >/dev/null
            paused="$paused $service"
        fi
    done
    for entry in $FILE_VOLUMES; do
        service="$(service_of "$entry")"; volume="$(volume_of "$entry")"; mount="$(mount_of "$entry")"
        log "Archiving $volume ($service:$mount)"
        # shellcheck disable=SC2086
        $COMPOSE run --rm --no-deps -T --entrypoint tar "$service" -czf - -C "$mount" . > "$target/$volume.tar.gz"
    done
    resume
}

backup() {
    target="$1"
    mkdir -p "$target"
    back_up_identity "$target"
    back_up_assurance "$target"
    back_up_files "$target"
    {
        printf 'created: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        # shellcheck disable=SC2086
        printf 'version: %s\n' "$($COMPOSE run --rm --no-deps -T --entrypoint python app -c 'import importlib.metadata as m; print(m.version("architectonic"))' 2>/dev/null || echo unknown)"
        printf 'items:\n'
        [ -d "$target/identity" ] && printf '  - identity\n'
        [ -f "$target/assurance-store.db" ] && printf '  - assurance-store.db\n'
        for entry in $FILE_VOLUMES; do printf '  - %s.tar.gz\n' "$(volume_of "$entry")"; done
    } > "$target/MANIFEST"
    log "Backup written to $target"
}

# Empty a volume and unpack an archive from stdin into it, so the result is the archive and not a merge.
replace_volume() {
    service="$1"; mount="$2"
    # shellcheck disable=SC2086,SC2016
    $COMPOSE run --rm --no-deps -T --entrypoint sh "$service" -c \
        'find "$1" -mindepth 1 -delete && tar -xzf - -C "$1"' restore "$mount"
}

volume_is_empty() {
    service="$1"; mount="$2"
    # shellcheck disable=SC2086,SC2016
    [ -z "$($COMPOSE run --rm --no-deps -T --entrypoint sh "$service" -c 'ls -A "$1"' list "$mount")" ]
}

restore_files() {
    source_dir="$1"
    for entry in $FILE_VOLUMES; do
        service="$(service_of "$entry")"; volume="$(volume_of "$entry")"; mount="$(mount_of "$entry")"
        archive="$source_dir/$volume.tar.gz"
        if [ ! -f "$archive" ]; then
            log "No archive for $volume, left as it is"
            continue
        fi
        case " $KEPT_WHEN_PRESENT " in
            *" $volume "*)
                if ! volume_is_empty "$service" "$mount"; then
                    log "Keeping $volume as it is: it records what happened after the backup"
                    continue
                fi ;;
        esac
        log "Restoring $volume ($service:$mount)"
        replace_volume "$service" "$mount" < "$archive"
        restored=$((restored + 1))
    done
}

restore_assurance() {
    source_dir="$1"
    [ -f "$source_dir/assurance-store.db" ] || return 0
    log "Restoring the assurance store"
    # shellcheck disable=SC2016
    in_app sh -c 'p="$(python -c "$1")" && rm -f "$p" "$p-wal" "$p-shm" && cat > "$p"' restore "$ASSURANCE_DB" \
        < "$source_dir/assurance-store.db"
    restored=$((restored + 1))
}

restore_identity() {
    source_dir="$1"
    [ -d "$source_dir/identity" ] || return 0
    log "Restoring the identity store, then replaying the revocations recorded since the backup"
    # shellcheck disable=SC2016
    tar -cf - -C "$source_dir/identity" . | in_app sh -c \
        'd="$(python -c "$1")" && mkdir -p "$d" && find "$d" -mindepth 1 -delete && tar -xf - -C "$d"' \
        restore "$IDENTITY_DIR"
    in_app arch-identity restore
    restored=$((restored + 1))
}

restore() {
    source_dir="$1"
    [ -d "$source_dir" ] || { log "ERROR: $source_dir is not a directory"; exit 1; }
    for service in $SERVICES; do
        if running "$service"; then
            log "ERROR: $service is running. Stop it first: docker compose stop $service"
            exit 1
        fi
    done
    restored=0
    # The files first: the journal the identity restore replays is among them.
    restore_files "$source_dir"
    restore_assurance "$source_dir"
    restore_identity "$source_dir"
    [ "$restored" -gt 0 ] || { log "ERROR: no backup item found in $source_dir"; exit 1; }
    log "Restored $restored item(s). Start the deployment: docker compose up -d"
}

[ $# -eq 2 ] || usage
case "$1" in
    backup) backup "$2" ;;
    restore) restore "$2" ;;
    *) usage ;;
esac
