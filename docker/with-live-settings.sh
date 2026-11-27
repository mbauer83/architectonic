#!/usr/bin/env sh
# ─────────────────────────────────────────────────────────────────────────────
# Run a command against the container's live settings document.
#
#   docker compose run --rm --no-deps --entrypoint with-live-settings app \
#       arch-repair upgrade --commit --settings /run/arch/settings.yaml --workspace /app
#
# A one-off container skips the entrypoint, so its /run/arch is empty and the
# toggles in .env (assurance on, its storage backends, the TLP ceiling) are applied
# nowhere. This derives the document exactly as the entrypoint does, then runs the
# command. `arch-update` runs its in-image upgrade and restore through it.
# ─────────────────────────────────────────────────────────────────────────────
set -eu

log() { printf '[with-live-settings] %s\n' "$*" >&2; }

# shellcheck source=docker/container-settings.sh
. /usr/local/lib/architectonic/container-settings.sh

apply_demo_defaults
derive_settings_document
assert_assurance_backends

[ $# -gt 0 ] || { log "usage: with-live-settings <command> [arguments...]"; exit 2; }
exec "$@"
