#!/usr/bin/env sh
# ─────────────────────────────────────────────────────────────────────────────
# Back up and restore the app container's volumes, one archive per volume.
#
#   docker/backup-volumes.sh backup  <directory>
#   docker/backup-volumes.sh restore <directory>
#
# Run it from the directory that holds docker-compose.yml and .env. To address
# another project or file, set COMPOSE, e.g.
#   COMPOSE="docker compose -p arch-staging -f /srv/arch/docker-compose.yml"
#
# Backup is cold: the app (and Caddy, with the https profile) is stopped while the
# archives are written, so the SQLCipher store, the git checkouts and the index are
# each in a state the backend itself left them in, and started again afterwards if
# it was running. Restore replaces the content of each volume that has an archive in
# <directory>, and refuses while either service is running. A project with no
# volumes yet gets them created. Start it afterwards with `docker compose up -d`.
#
# Every archive is written and read by the image of the service that mounts the
# volume, as that service's user, through stdin and stdout: no helper image, and
# the host directory needs no particular owner.
#
# What is NOT in a backup, on purpose:
#   * the secrets (./secrets): keep them apart. The assurance vault in arch-home
#     opens only with the master password, so a backup without it is unreadable
#     by design, and both together are the whole of the store's protection;
#   * arch-models: the embedding model, downloaded again on the next start that
#     needs it;
#   * caddy-config: Caddy's autosaved configuration, written again on start.
# caddy-data holds Caddy's internal CA and certificates; without it, clients have
# to trust a new root after a restore.
# arch-data holds the git checkouts in cleartext. Store the archives where only
# the people who may read the engagements can read them.
# ─────────────────────────────────────────────────────────────────────────────
set -eu

COMPOSE="${COMPOSE:-docker compose}"

# service:volume:mount — each volume, the service that mounts it and where (docker-compose.yml).
VOLUMES="
app:arch-state:/app/.arch
app:arch-data:/data
app:arch-assurance:/app/.arch-assurance
app:arch-identity:/app/.arch-identity
app:arch-home:/home/arch
caddy:caddy-data:/data
"
SERVICES="app caddy"

log() { printf '[backup-volumes] %s\n' "$*" >&2; }

usage() {
    log "usage: $0 backup|restore <directory>"
    exit 2
}

running() {
    # shellcheck disable=SC2086
    [ -n "$($COMPOSE ps --status running -q "$1" 2>/dev/null)" ]
}

# The fields of one VOLUMES entry.
service_of() { printf '%s' "${1%%:*}"; }
volume_of() { rest="${1#*:}"; printf '%s' "${rest%%:*}"; }
mount_of() { rest="${1#*:}"; printf '%s' "${rest#*:}"; }

backup() {
    target="$1"
    mkdir -p "$target"
    stopped=""
    for service in $SERVICES; do
        if running "$service"; then
            stopped="$stopped $service"
            log "Stopping $service for a consistent backup"
            # shellcheck disable=SC2086
            $COMPOSE stop "$service" >/dev/null
        fi
    done
    for entry in $VOLUMES; do
        service="$(service_of "$entry")"; volume="$(volume_of "$entry")"; mount="$(mount_of "$entry")"
        log "Archiving $volume ($service:$mount)"
        # shellcheck disable=SC2086
        $COMPOSE run --rm --no-deps -T --entrypoint tar "$service" -czf - -C "$mount" . > "$target/$volume.tar.gz"
    done
    {
        printf 'created: %s\n' "$(date -u +%Y-%m-%dT%H:%M:%SZ)"
        # shellcheck disable=SC2086
        printf 'version: %s\n' "$($COMPOSE run --rm --no-deps -T --entrypoint python app -c 'import importlib.metadata as m; print(m.version("architectonic"))' 2>/dev/null || echo unknown)"
        printf 'volumes:\n'
        for entry in $VOLUMES; do printf '  - %s\n' "$(volume_of "$entry")"; done
    } > "$target/MANIFEST"
    for service in $stopped; do
        log "Starting $service again"
        # shellcheck disable=SC2086
        $COMPOSE start "$service" >/dev/null
    done
    log "Backup written to $target"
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
    for entry in $VOLUMES; do
        service="$(service_of "$entry")"; volume="$(volume_of "$entry")"; mount="$(mount_of "$entry")"
        archive="$source_dir/$volume.tar.gz"
        if [ ! -f "$archive" ]; then
            log "No archive for $volume, left as it is"
            continue
        fi
        log "Restoring $volume ($service:$mount)"
        # Empty the volume first, so the restored state is the archived state and not a merge.
        # shellcheck disable=SC2086,SC2016
        $COMPOSE run --rm --no-deps -T --entrypoint sh "$service" -c \
            'find "$1" -mindepth 1 -delete && tar -xzf - -C "$1"' restore "$mount" < "$archive"
        restored=$((restored + 1))
    done
    [ "$restored" -gt 0 ] || { log "ERROR: no archive found in $source_dir"; exit 1; }
    log "Restored $restored volume(s). Start the deployment: docker compose up -d"
}

[ $# -eq 2 ] || usage
case "$1" in
    backup) backup "$2" ;;
    restore) restore "$2" ;;
    *) usage ;;
esac
