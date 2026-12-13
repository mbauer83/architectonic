# syntax=docker/dockerfile:1.7
# ─────────────────────────────────────────────────────────────────────────────
# Architectonic — multi-stage image
#   stage 1 (frontend) : build the Vue SPA  → /build/dist
#   stage 2 (builder)  : resolve Python deps with uv into /app/.venv, plantuml.jar,
#                        Graphviz built from its pinned upstream source into /app/tools/graphviz,
#                        and a Java runtime holding only the modules PlantUML uses (/opt/java)
#   stage 3 (runtime)  : slim image with the diagram runtime, source tree, and venv
#
# The runtime stage deliberately preserves the /app source layout (src/, config/,
# pyproject.toml, plantuml.jar, tools/gui/dist) because the app discovers resources
# (plantuml.jar, settings, the SPA) by walking the source tree — not via packaged
# data. The Python project is installed editable into /app/.venv accordingly.
# ─────────────────────────────────────────────────────────────────────────────

# ── Stage 1: Build the Vue SPA ───────────────────────────────────────────────
FROM node:24-alpine AS frontend

WORKDIR /build
# Cache deps on package manifests only.
# .npmrc too: its release-age floor and engine-strict apply to this install as to any other.
COPY tools/gui/package*.json tools/gui/.npmrc ./
RUN npm ci
# Build the SPA. `generate-types` self-skips when uv is absent and uses the
# committed tools/gui/src/domain/types.generated.ts.
COPY tools/gui/ ./
RUN npm run build


# ── Stage 2: Resolve Python dependencies with uv ─────────────────────────────
FROM ghcr.io/astral-sh/uv:python3.14-trixie-slim AS builder

# uv tuning for reproducible, cache-friendly container builds.
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never

# Optional dependency extras baked into the image. Defaults to the full assurance
# storage matrix (S3 + Azure WORM archives). For a leaner image without cloud
# archive support, build with: --build-arg ARCH_PIP_EXTRAS=""
ARG ARCH_PIP_EXTRAS="--extra cloud-archive"

WORKDIR /app

# A JDK, so `get-diagram-runtime` can verify the jar and the Graphviz it builds draw together and the
# runtime's Java can be cut down to what PlantUML uses (below); a C toolchain and Graphviz's two
# build-time libraries, to build it. None of them reaches the runtime.
RUN apt-get update \
    && apt-get install -y --no-install-recommends default-jdk-headless \
        build-essential pkg-config libexpat1-dev zlib1g-dev \
    && rm -rf /var/lib/apt/lists/*

# Layer 1: dependencies only (cached unless lockfile/manifest change).
# --no-install-project installs just the third-party deps; the served backend's web stack is a
# core dependency. Extras:
#   cloud-archive  → boto3 + azure-* so the full assurance storage matrix works
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev --no-install-project ${ARCH_PIP_EXTRAS}

# Layer 2: the project source + editable install of the project itself.
COPY src/ src/
COPY config/ config/
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-dev ${ARCH_PIP_EXTRAS}

# The diagram runtime, as the product declares it: the pinned plantuml.jar (sibling of pyproject.toml,
# where the app looks) and Graphviz at the version and source digest `get-diagram-runtime` pins, built
# into tools/graphviz, which the renderer looks in before PATH. Debian trixie's Graphviz is 2.42, which
# crashes laying out shapes current releases draw.
RUN .venv/bin/get-diagram-runtime --graphviz-mode source

# The runtime's Java: the JDK's own runtime cut down by jlink to the modules the pinned jar uses, as jdeps
# reads them from it. PlantUML is the only Java program the image runs.
# The Debian package that JDK came from is recorded beside it: the runtime stage names its source in the image.
RUN jlink --add-modules "$(jdeps --ignore-missing-deps --multi-release base --print-module-deps plantuml.jar)" \
        --strip-debug --no-man-pages --no-header-files --compress=zip-6 --output /opt/java \
    && GRAPHVIZ_DOT=tools/graphviz/bin/dot /opt/java/bin/java -Djava.awt.headless=true -jar plantuml.jar -version \
    && .venv/bin/python -m src.infrastructure.bootstrap.image_source_notice jdk-origin --output /opt/java/DEBIAN-SOURCE


# ── Stage 3: Runtime ─────────────────────────────────────────────────────────
FROM python:3.14-slim-trixie AS runtime

# Diagram runtime (the libraries the Java and the Graphviz built above link, and fonts), git/ssh for
# repo sync, curl for health.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libexpat1 \
        zlib1g \
        libfreetype6 \
        liblcms2-2 \
        libjpeg62-turbo \
        libfontconfig1 \
        libharfbuzz0b \
        fonts-dejavu-core \
        git \
        openssh-client \
        curl \
        ca-certificates \
    && rm -rf /var/lib/apt/lists/*

# Non-root runtime user with a real, persistable HOME (the assurance Fernet vault
# lives at $HOME/.config/arch-assurance/vault.enc). The image runs with a read-only
# root filesystem (docker-compose.yml: read_only); everything it writes is one of the
# volumes or tmpfs mounts named below.
ARG ARCH_UID=10001
ARG ARCH_GID=10001
RUN groupadd --gid ${ARCH_GID} arch \
    && useradd --uid ${ARCH_UID} --gid ${ARCH_GID} --create-home --home-dir /home/arch arch

# ARCH_SETTINGS_PATH is the live settings document: the entrypoint derives it on every
# start from /app/config/settings.yaml (baked, or mounted read-only by the operator)
# and the .env toggles, in /run/arch, a tmpfs. Set here rather than in the entrypoint
# so `docker compose exec app arch-assurance …` reads the same document the backend does.
#
# PlantUML: up to three long-lived JVMs share the container's memory limit, so each gets
# a heap ceiling, and an idle one is stopped after a minute instead of five. Both are
# ordinary environment variables; override them in .env.
ENV PATH="/app/.venv/bin:/opt/java/bin:${PATH}" \
    JAVA_HOME=/opt/java \
    PYTHONUNBUFFERED=1 \
    HOME=/home/arch \
    ARCH_BACKEND_STATE_DIR=/app/.arch \
    ARCH_SETTINGS_PATH=/run/arch/settings.yaml \
    ARCH_PLANTUML_MAX_HEAP=512m \
    ARCH_PLANTUML_IDLE_SECONDS=60

WORKDIR /app

# Source tree + resolved venv + diagram jar. The editable .pth in /app/.venv
# points at /app/src, so the path layout below must match the builder's.
COPY --from=builder /app/.venv /app/.venv
COPY --from=builder /app/plantuml.jar /app/plantuml.jar
COPY --from=builder /app/tools/graphviz /app/tools/graphviz
COPY --from=builder /opt/java /opt/java
COPY --from=builder /app/pyproject.toml /app/pyproject.toml
# License + third-party notices ride in the image adopters receive (I-L3).
COPY LICENSE THIRD-PARTY-NOTICES.md /app/
# The licence texts of the third-party binaries this image carries. Whoever publishes the image
# conveys those binaries, the project's own release among them; the apt packages also carry
# their own texts under /usr/share/doc/*/copyright.
COPY licenses/texts/ /app/licenses/texts/
COPY src/ /app/src/
# Where the source of each of those binaries is, written from what this build used: the Graphviz
# release and digest, the Debian package the Java runtime was cut from, the PlantUML release, and
# the source package of every Debian package installed above. It also names the release asset that
# carries a copy of all of it, which `image_source_bundle produce`, run in this image, assembles.
RUN python -m src.infrastructure.bootstrap.image_source_notice write --jdk-origin /opt/java/DEBIAN-SOURCE \
        --output /app/licenses/CORRESPONDING-SOURCE.md
COPY config/ /app/config/
# The product skills the read mounts serve over MCP (skills extension), from the directory the
# source tree holds them in; the contributor skills in skills-contrib/ are not part of a deployment.
COPY skills/ /app/skills/
# The server-oriented settings are the template the entrypoint derives the live
# document from (ARCH_SETTINGS_PATH, above). Operators override declarative values via
# .env, or by mounting their own settings.yaml here read-only. They do not opt in to
# the unauthenticated non-loopback bind: the compose file states that on the command
# line, where it is visible (see docs/reference/docker-compose.md).
RUN cp /app/config/settings.server.yaml /app/config/settings.yaml
# Pre-built SPA, served by the backend at /.
COPY --from=frontend /build/dist/ /app/tools/gui/dist/

# Entrypoint orchestrates non-interactive init/unlock + backend start. The settings steps
# are a library it shares with `with-live-settings`, through which a one-off container
# (`arch-update`'s in-image upgrade) reads the same live settings document.
COPY docker/entrypoint.sh /usr/local/bin/entrypoint.sh
COPY docker/with-live-settings.sh /usr/local/bin/with-live-settings
COPY docker/container-settings.sh /usr/local/lib/architectonic/container-settings.sh
RUN chmod 0755 /usr/local/bin/entrypoint.sh /usr/local/bin/with-live-settings \
    && chmod 0644 /usr/local/lib/architectonic/container-settings.sh

# The source is compiled here, because at run time /app is read-only and every start
# would otherwise compile it again in memory.
RUN python -m compileall -q /app/src

# Writable locations, and only these: state, cloned repos, the assurance store, the
# identity store (accounts, sessions, tokens, the decision log and the policy sets), the
# revocation journal, on a volume of its own, the embedding model (fetched on
# first start when semantic search is on), HOME (the vault, git and ssh state), and
# /run/arch for the live settings document. They are pre-created and owned by the
# runtime user so named volumes and tmpfs mounts over them inherit that ownership.
# The code itself stays root-owned: the process that serves it cannot rewrite it.
RUN mkdir -p /app/.arch /app/.arch-assurance /app/.arch-identity /app/.arch-identity-journal \
        /app/models /data /run/arch \
    && chown -R arch:arch /app/.arch /app/.arch-assurance /app/.arch-identity /app/.arch-identity-journal \
        /app/models /data /run/arch /home/arch

USER arch
EXPOSE 8000

HEALTHCHECK --interval=15s --timeout=5s --start-period=40s --retries=5 \
    CMD curl -fsS http://localhost:8000/health || exit 1

ENTRYPOINT ["/usr/local/bin/entrypoint.sh"]
