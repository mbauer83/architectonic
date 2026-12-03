# shellcheck shell=sh
# ─────────────────────────────────────────────────────────────────────────────
# The container's live settings document, derived from the template and the
# environment. Sourced by docker/entrypoint.sh on every start, and by
# docker/with-live-settings.sh, which runs a maintenance command (the in-image
# `arch-repair upgrade` that `arch-update` performs) against the same document
# the backend would read. One definition, so the two cannot disagree about which
# stores and caches a deployment has.
#
# Callers define log() before sourcing this.
# ─────────────────────────────────────────────────────────────────────────────

is_enabled() {
    case "$(printf '%s' "${1:-}" | tr '[:upper:]' '[:lower:]')" in
        0 | false | no | off | "") return 1 ;;
        *) return 0 ;;
    esac
}

# ARCH_DEMO is one switch for the optional setup steps. Each is only DEFAULTED here,
# so an explicit environment variable still wins and a real deployment that never
# sets ARCH_DEMO is unaffected.
apply_demo_defaults() {
    if is_enabled "${ARCH_DEMO:-false}"; then
        ARCH_ENABLE_ASSURANCE="${ARCH_ENABLE_ASSURANCE:-true}"
        ARCH_IMPORT_GUIDANCE="${ARCH_IMPORT_GUIDANCE:-true}"
        ARCH_SEED_ASSURANCE="${ARCH_SEED_ASSURANCE:-true}"
        ARCH_SEMANTIC_SEARCH="${ARCH_SEMANTIC_SEARCH:-true}"
        export ARCH_ENABLE_ASSURANCE ARCH_IMPORT_GUIDANCE ARCH_SEED_ASSURANCE ARCH_SEMANTIC_SEARCH
        log "Demo mode: assurance=$ARCH_ENABLE_ASSURANCE guidance-import=$ARCH_IMPORT_GUIDANCE seed=$ARCH_SEED_ASSURANCE semantic-search=$ARCH_SEMANTIC_SEARCH"
    fi
}

# Copy the template to ARCH_SETTINGS_PATH and apply the .env toggles to the copy.
# Sets and exports SETTINGS_PATH, ARCH_SETTINGS_PATH and ASSURANCE_ON.
derive_settings_document() {
    # The container's live settings document is the deployment identity. Upgrade
    # discovery and the runtime read the SAME document through ARCH_SETTINGS_PATH,
    # so both resolve byte-identical canonical store/cache paths. (Distinct from
    # ARCH_SETTINGS_FILE, which is a host-side Compose bind-mount source.)
    #
    # The root filesystem is read-only, so the live document is derived on every start:
    # copied from the template at /app/config/settings.yaml (baked into the image, or the
    # operator's own file mounted read-only over it) to ARCH_SETTINGS_PATH, which the
    # image points at a tmpfs, and then adjusted by the .env toggles below. Nothing a
    # previous start wrote survives a restart, so the toggles stay authoritative.
    SETTINGS_TEMPLATE="/app/config/settings.yaml"
    SETTINGS_PATH="${ARCH_SETTINGS_PATH:-$SETTINGS_TEMPLATE}"
    export ARCH_SETTINGS_PATH="$SETTINGS_PATH"
    if [ "$SETTINGS_PATH" != "$SETTINGS_TEMPLATE" ] && [ -f "$SETTINGS_TEMPLATE" ]; then
        mkdir -p "$(dirname "$SETTINGS_PATH")"
        cp "$SETTINGS_TEMPLATE" "$SETTINGS_PATH"
        chmod 0600 "$SETTINGS_PATH"
    fi

    # Reconcile the module-enabled flag with the toggle every start so the state is
    # deterministic regardless of what a previous run wrote to settings.yaml.
    ASSURANCE_ON="${ARCH_ENABLE_ASSURANCE:-false}"
    if [ -f "$SETTINGS_PATH" ]; then
        ARCH_ASSURANCE_ON="$ASSURANCE_ON" \
        ARCH_MAX_CLASSIFICATION="${ARCH_MAX_CLASSIFICATION:-}" \
        ARCH_SEMANTIC_SEARCH="${ARCH_SEMANTIC_SEARCH:-}" \
        ARCH_AUTH_MODE="${ARCH_AUTH_MODE:-}" \
        ARCH_AUTH_TRANSPORT="${ARCH_AUTH_TRANSPORT:-}" \
        ARCH_PUBLIC_ORIGIN="${ARCH_PUBLIC_ORIGIN:-}" \
        ARCH_TRUSTED_PROXIES="${ARCH_TRUSTED_PROXIES:-}" \
        ARCH_CLIENT_NETWORKS="${ARCH_CLIENT_NETWORKS:-}" \
        python - "$SETTINGS_PATH" <<'PY'
import os, sys, yaml
path = sys.argv[1]
data = yaml.safe_load(open(path, encoding="utf-8").read()) or {}
data.setdefault("modules", {}).setdefault("assurance", {})["enabled"] = (
    os.environ["ARCH_ASSURANCE_ON"] == "true"
)
tlp = os.environ.get("ARCH_MAX_CLASSIFICATION", "")
if tlp:
    data.setdefault("storage", {}).setdefault("assurance", {})["max_classification"] = tlp
# Only when stated: unset leaves whatever a mounted settings document says.
semantic = os.environ.get("ARCH_SEMANTIC_SEARCH", "").strip().lower()
if semantic:
    storage = data.setdefault("storage", {})
    read_model = storage.get("read_model") or {}
    read_model["semantic_search"] = semantic not in {"0", "false", "no", "off"}
    storage["read_model"] = read_model
# Accounts: each only when stated, so a mounted settings document that says it all is left alone.
auth = data.get("auth") or {}
for key, name in (("mode", "ARCH_AUTH_MODE"), ("transport", "ARCH_AUTH_TRANSPORT"),
                  ("public_origin", "ARCH_PUBLIC_ORIGIN")):
    stated = os.environ.get(name, "").strip()
    if stated:
        auth[key] = stated
for key, name in (("trusted_proxies", "ARCH_TRUSTED_PROXIES"), ("client_networks", "ARCH_CLIENT_NETWORKS")):
    stated = [part.strip() for part in os.environ.get(name, "").split(",") if part.strip()]
    if stated:
        auth[key] = stated
if auth:
    data["auth"] = auth
# With accounts the deployment must say where browsers reach it; without them nothing needs it.
if auth.get("mode") == "required" and not str(auth.get("public_origin") or "").strip():
    sys.exit(
        "[entrypoint] ERROR: ARCH_PUBLIC_ORIGIN is not set, and accounts are on (ARCH_AUTH_MODE=required,"
        " the default).\n"
        "             Set it in .env to the address browsers use, e.g. http://arch.intranet.example:8000.\n"
        "             To serve without accounts on a network that guards the address itself, set"
        " ARCH_AUTH_MODE=none\n"
        "             and ARCH_ALLOW_REMOTE_WITHOUT_AUTH=true instead (docs/reference/docker-compose.md)."
    )
with open(path, "w", encoding="utf-8") as fh:
    yaml.safe_dump(data, fh, default_flow_style=False, allow_unicode=True)
PY
    fi
    export SETTINGS_PATH ASSURANCE_ON
}

# The backend's flag for serving beyond the loopback without accounts: given only where .env states both
# that accounts are off and that the network guards the address, so neither alone opens the deployment.
remote_without_auth_flag() {
    if [ "${ARCH_AUTH_MODE:-}" = "none" ] && is_enabled "${ARCH_ALLOW_REMOTE_WITHOUT_AUTH:-false}"; then
        printf '%s\n' "--allow-remote-without-auth"
    fi
}

# Assert the env-selected assurance backends and activation policy into the document.
assert_assurance_backends() {
    if [ "$ASSURANCE_ON" = "true" ]; then
        store="${ARCH_ASSURANCE_STORE_BACKEND:-sqlcipher}"
        signals="${ARCH_ASSURANCE_SIGNALS_BACKEND:-sqlcipher-colocated}"
        archive="${ARCH_ASSURANCE_ARCHIVE_BACKEND:-standard}"
        # 'persistent' rather than the code default 'manual', and the container is the reason. Under
        # 'manual' a newly started process opens nothing until someone authorizes it — which is right on
        # a workstation, where a restart is a human act. Here the process that starts is `arch-backend`
        # at the end of the entrypoint, and there is nobody inside the container to authorize it, so the
        # store would stay locked after every `docker compose up` and every restart. Set explicitly
        # rather than inherited so the deployment states its own posture; override with
        # ARCH_ASSURANCE_ACTIVATION_POLICY=manual to require a deliberate
        # `docker compose exec … arch-assurance unlock` instead.
        policy="${ARCH_ASSURANCE_ACTIVATION_POLICY:-persistent}"
        log "Assurance enabled — store=$store signals=$signals archive=$archive activation=$policy"
        # Assert the env-selected backends and activation policy into the settings document
        # (merge: leaves max_classification and other declarative keys untouched).
        arch-assurance use-backend "$store" --signals "$signals" --archive-backend "$archive" \
            --activation-policy "$policy" >/dev/null
    fi
}
