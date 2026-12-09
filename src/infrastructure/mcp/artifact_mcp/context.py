"""context.py — shared MCP server context for model query/verify/write tools.

Shared context helpers for the artifact MCP servers by factoring out:
- repo root resolution
- cache keys and cached ArtifactRepository/ArtifactRegistry
- verifier construction and cache clearing

This module contains no MCPServer tool registrations.
"""

import threading
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path
from typing import Literal

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, reader_scope
from src.application.ports import ReadableArtifactStore
from src.application.read_models import ReadModelVersion
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.config.repo_paths import MODEL
from src.config.workspace_paths import resolve_mount, resolve_workspace_repo_roots
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import as_elements, combined_artifact_index, shared_artifact_index
from src.infrastructure.artifact_index.bootstrap import notify_paths_changed
from src.infrastructure.artifact_index.coordination import (
    publish_authoritative_mutation,
    publish_background_refresh_completed,
    wait_for_write_queue_drain,
)
from src.infrastructure.mcp.artifact_mcp._background_refresh_queue import (
    REFRESH_DEBOUNCE_S,
    queue_for,
    refresh_worker,
)
from src.infrastructure.search.provider import semantic_provider_for
from src.infrastructure.verification.verifier_factory import build_artifact_verifier

RepoPreset = Literal[
    "engagement",
    "enterprise",
]

RepoScope = Literal["engagement", "enterprise", "both"]


def expand_artifact_id(registry_or_repo, artifact_id: str) -> str:
    """Expand a short or stale-slug entity ID to the current canonical full ID.

    Connection IDs (containing '---') are returned unchanged — they are already
    stable (slug-free endpoints) after the WS6 canonical-key migration.
    """
    from src.domain.artifact_id import stable_id as _stable_id  # noqa: PLC0415

    if "---" in artifact_id:
        return artifact_id
    short = _stable_id(artifact_id)
    for candidate in registry_or_repo.entity_ids():
        if _stable_id(candidate) == short:
            return candidate
    return artifact_id


def workspace_root() -> Path:
    # .../src/infrastructure/mcp/artifact_mcp/context.py ->
    # parents[0]=artifact_mcp, [1]=mcp, [2]=infrastructure, [3]=src, [4]=repo root
    #
    # Where the *code* lives, which is only the workspace by coincidence — a true one in a checkout
    # a developer also models in, and in the container, where `arch-workspace.yaml` is mounted beside
    # the code at /app. It is not the workspace when one installed copy serves another directory, so
    # this is the fallback for a process with no served roots, never the first answer inside a
    # backend. See `_served_repo_roots`.
    return Path(__file__).resolve().parents[4]


def _served_repo_roots() -> tuple[Path, Path] | None:
    """The roots this backend was told to serve, if it is a backend at all.

    The authority, because it is the only source that answers *this process's* question. Resolving
    from the code's own directory instead sent a second backend's tools — reads, writes and
    deletes alike — into the first workspace's model, while `/api/backend-identity` truthfully
    reported the roots it had been given. Nothing failed; the wrong repository simply answered.

    Absent outside a backend (the stdio bridges proxy, so this is really "no REST state installed"),
    where the code-relative workspace is the right fallback.
    """
    try:
        from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return None
    roots = gui_state.configured_roots()
    return (roots[0], roots[1]) if len(roots) >= 2 else None


def _workspace_repo_roots() -> tuple[Path, Path] | None:
    return _served_repo_roots() or resolve_workspace_repo_roots(workspace_root())


def _configured_repo_root(*names: str) -> Path | None:
    import os

    value = next((os.getenv(name) for name in names if os.getenv(name)), None)
    return Path(value).expanduser() if value is not None else None


def _served_engagement_root() -> Path | None:
    """The engagement root this backend serves, whether or not it also serves an enterprise one."""
    try:
        from src.infrastructure.rest.routers import state as gui_state  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return None
    return gui_state.maybe_engagement_root()


def _addressed_engagement_root() -> Path | None:
    """The root of the engagement the current unit of work addressed, where it addressed one — or where
    this backend serves several, which leaves no other engagement to mean.

    Raises `RuntimeError`, as an unresolvable root does, where the work is about an engagement this
    backend does not serve or about none of the several it does.
    """
    try:
        from src.infrastructure.rest.routers import _served  # noqa: PLC0415
    except Exception:  # noqa: BLE001
        return None
    if _served.bound_name() is None and len(_served.served()) < 2:
        return None
    served = _served.current()
    if served is None:
        raise RuntimeError("This call is addressed to no engagement this backend serves.")
    return served.root


def default_engagement_repo_root() -> Path:
    # Before the process's own configuration: an address that names an engagement means that one,
    # whatever root the process was started on or told about in its environment.
    addressed = _addressed_engagement_root()
    if addressed is not None:
        return addressed
    configured = _configured_repo_root("ARCH_MCP_MODEL_REPO_ROOT", "ARCH_REPO_ROOT")
    if configured is not None:
        return configured
    # A backend serving an engagement repository alone still serves *that* one: falling through to
    # the code's own workspace here pointed its tools, and the confinement of their arguments, at a
    # repository the backend was never given.
    served = _served_engagement_root()
    if served is not None:
        return served
    roots = _workspace_repo_roots()
    if roots is None:
        raise RuntimeError(
            "Could not resolve engagement repo root. "
            "Run `arch-init` or provide arch-workspace.yaml / ARCH_MCP_MODEL_REPO_ROOT."
        )
    return roots[0]


def default_enterprise_repo_root() -> Path:
    configured = _configured_repo_root("ARCH_ENTERPRISE_ROOT")
    if configured is not None:
        return configured
    roots = _workspace_repo_roots()
    if roots is None:
        raise RuntimeError("Could not resolve enterprise repo root. Run `arch-init` or provide arch-workspace.yaml.")
    return roots[1]


def repo_root_from_preset(preset: RepoPreset) -> Path:
    if preset == "engagement" and (addressed := _addressed_engagement_root()) is not None:
        return addressed  # "the engagement" is the one the address named, not the workspace's active one
    roots = _workspace_repo_roots()
    if roots is None:
        raise RuntimeError(
            "Could not resolve workspace repo roots for repo_preset. Run `arch-init` or provide arch-workspace.yaml."
        )
    match preset:
        case "engagement":
            return roots[0]
        case "enterprise":
            return roots[1]


def _absolutized(p: Path) -> Path:
    return p if p.is_absolute() else workspace_root() / p


def resolve_repo_root(*, repo_root: str | None, repo_preset: RepoPreset | None) -> Path:
    if repo_root:
        return _absolutized(Path(repo_root).expanduser())
    if repo_preset:
        return repo_root_from_preset(repo_preset)
    return _absolutized(default_engagement_repo_root())


def resolve_enterprise_repo_root(*, enterprise_root: str | None) -> Path:
    if enterprise_root:
        return _absolutized(Path(enterprise_root).expanduser())
    return default_enterprise_repo_root()


def resolve_repo_roots(
    *,
    repo_scope: RepoScope,
    repo_root: str | None,
    repo_preset: RepoPreset | None,
    enterprise_root: str | None,
) -> list[Path]:
    return resolve_repo_selection(
        repo_scope=repo_scope, repo_root=repo_root, repo_preset=repo_preset, enterprise_root=enterprise_root,
    )[0]


def resolve_repo_selection(
    *,
    repo_scope: RepoScope,
    repo_root: str | None,
    repo_preset: RepoPreset | None,
    enterprise_root: str | None,
) -> tuple[list[Path], Path]:
    """The roots selected for the query, and the configured enterprise root for ownership."""
    engagement = resolve_repo_root(repo_root=repo_root, repo_preset=repo_preset)
    enterprise = resolve_enterprise_repo_root(enterprise_root=enterprise_root)
    roots: list[Path] = []
    if repo_scope in ("engagement", "both"):
        roots.append(engagement)
    if repo_scope in ("enterprise", "both"):
        roots.append(enterprise)
    return roots, enterprise


def roots_key(roots: list[Path]) -> str:
    return "|".join(str(p.resolve()) for p in roots)


def _shared_state_repo_for_roots(roots: list[Path]) -> ArtifactRepository | None:
    try:
        from src.infrastructure.rest.routers import state as gui_state
    except Exception:  # noqa: BLE001
        return None

    repo = gui_state.whole_repo()
    if repo is None:
        return None
    configured = gui_state.configured_roots()
    wanted = [p.resolve() for p in roots]
    if configured == wanted:
        return repo
    return None


def repo_cached(roots_key_str: str) -> ArtifactRepository:
    """The repository over these roots, as whoever this tool call acts for reads it."""
    return whole_repo_cached(roots_key_str).read_as(reader_scope())


def _index_for_roots(roots: list[Path]) -> ReadableArtifactStore:
    """Open the roots in MCP selection order, which carries their roles for a two-tier selection."""
    if len(roots) == 2:
        return combined_artifact_index(roots[0], roots[1])
    if len(roots) == 1:
        configured = _configured_repo_root("ARCH_ENTERPRISE_ROOT")
        if configured is None and (workspace := _workspace_repo_roots()) is not None:
            configured = workspace[1]
        if configured is not None and roots[0].resolve() == configured.resolve():
            return shared_artifact_index([resolve_mount(roots[0], scope="enterprise")])
    return shared_artifact_index(roots)


@lru_cache(maxsize=8)
def whole_repo_cached(roots_key_str: str) -> ArtifactRepository:
    roots = [Path(p) for p in roots_key_str.split("|") if p]
    shared = _shared_state_repo_for_roots(roots)
    if shared is not None:
        return shared
    # A reader's repository: a promoted element read as one element; `registry_cached` keeps the index itself.
    index = as_elements(_index_for_roots(roots))
    return ArtifactRepository(
        index,
        excluded_entity_types=process_runtime_catalogs().ontology.entity_types_with_class("internal"),
        semantic_provider=semantic_provider_for(index),
        scope=UNRESTRICTED,
    )


@lru_cache(maxsize=8)
def registry_cached(roots_key_str: str) -> ArtifactRegistry:
    roots = [Path(p) for p in roots_key_str.split("|") if p]
    return ArtifactRegistry(_index_for_roots(roots))


def verifier_for(roots_key_str: str, *, include_registry: bool) -> ArtifactVerifier:
    from src.application.candidate_repository import committed_repository  # noqa: PLC0415

    catalogs = process_runtime_catalogs()
    # The committed CandidateRepository lets datatype type-reference resolution (E332) see
    # classifiers defined in other diagrams; same-diagram references are resolved by the
    # projection from the diagram under verification (compile_projection's same-write step).
    committed_repo = committed_repository(repo_cached(roots_key_str))
    registry = registry_cached(roots_key_str) if include_registry else None
    return build_artifact_verifier(
        registry, catalogs=catalogs, committed_repo=committed_repo, icon_library=_icon_library_for(roots_key_str)
    )


def _icon_library_for(roots_key_str: str) -> ArtifactRepository | None:
    """The icon library an engagement-scoped write sees: the engagement's, then its enterprise's.

    Icons are the one kind an engagement references across tiers without a proxy (D6), so a write
    verified against the engagement alone would refuse an enterprise icon it may use. The enterprise
    joined is the one of the workspace this engagement belongs to — never another checkout's.
    """
    roots = [Path(p) for p in roots_key_str.split("|") if p]
    workspace = _workspace_repo_roots()
    if len(roots) != 1 or workspace is None or not workspace[1].exists():
        return None
    engagement, enterprise = workspace
    if roots[0].resolve() != engagement.resolve():
        return None
    return repo_cached(roots_key([engagement, enterprise]))


def _refresh_repo_now(roots: list[Path]) -> ReadModelVersion:
    # Operate directly on the shared index — the ArtifactRepository is a thin
    # wrapper and both would resolve to the same ArtifactIndex instance, so
    # calling through both used to trigger two full refreshes under the lock.
    index = shared_artifact_index(roots)
    index.refresh()
    registry_cached.cache_clear()
    return index.read_model_version()


def _apply_paths_now(roots: list[Path], paths: list[Path]) -> ReadModelVersion:
    # Broadcasting via notify_paths_changed (not calling index.apply_file_changes directly)
    # is load-bearing: `roots` reflects only *this* caller's scope (e.g. engagement-only for
    # edit_tools.py), but other live cached ArtifactIndex singletons for overlapping physical
    # repos (e.g. the engagement+enterprise-combined index the REST/GUI layer holds) must see
    # this write too, or they silently serve a stale existence check until a manual reindex —
    # notify_paths_changed already applies changes to every registered index whose mounts
    # overlap the given paths (see bootstrap.py), so it is the correct universal write-commit
    # hook, not just the git-sync hook it also used to look like.
    index = shared_artifact_index(roots)  # ensures this scope's index exists/is registered
    notify_paths_changed(paths)
    registry_cached.cache_clear()
    return index.read_model_version()


def _normalize_roots(root_or_roots: Path | list[Path]) -> list[Path]:
    roots = root_or_roots if isinstance(root_or_roots, list) else [root_or_roots]
    return [root.resolve() for root in roots]


def _infer_repo_roots_from_paths(paths: list[Path]) -> list[Path]:
    inferred: list[Path] = []
    seen: set[Path] = set()
    for path in paths:
        resolved = path.resolve()
        for candidate in (resolved, *resolved.parents):
            if (candidate / MODEL).is_dir():
                root = candidate.resolve()
                if root not in seen:
                    inferred.append(root)
                    seen.add(root)
                break
    return inferred


def apply_authoritative_changes(changed_paths: list[Path], repo_roots: list[Path]) -> ReadModelVersion | None:
    if not changed_paths:
        return None
    roots = _normalize_roots(repo_roots)
    paths = [path.resolve() for path in changed_paths]
    version = _apply_paths_now(roots, paths)
    publish_authoritative_mutation(roots, changed_paths=paths, version=version)
    return version


def enqueue_background_refresh(
    repo_roots: list[Path],
    *,
    changed_paths: list[Path] | None = None,
    full_refresh: bool,
) -> None:
    roots = _normalize_roots(repo_roots)
    queue = queue_for(roots_key(roots))
    with queue.cond:
        if full_refresh:
            queue.pending_full = True
            queue.pending_paths = set()
        elif changed_paths:
            if queue.pending_paths is None:
                queue.pending_paths = set()
            queue.pending_paths.update(path.resolve() for path in changed_paths)
        queue.next_due_monotonic = time.monotonic() + REFRESH_DEBOUNCE_S
        if queue.worker is None or not queue.worker.is_alive():
            queue.worker = threading.Thread(
                target=refresh_worker,
                args=(
                    roots, queue, _refresh_repo_now, _apply_paths_now,
                    wait_for_write_queue_drain, publish_background_refresh_completed,
                ),
                daemon=True,
                name=f"model-refresh:{roots_key(roots)}",
            )
            queue.worker.start()
        queue.cond.notify_all()


@dataclass
class AuthoritativeMutationContext:
    repo_roots: list[Path]
    changed_paths: set[Path] = field(default_factory=set)

    def record_changed(self, path: Path) -> None:
        self.changed_paths.add(path.resolve())

    def finalize(self) -> ReadModelVersion | None:
        roots = _normalize_roots(self.repo_roots)
        if not self.changed_paths:
            return None
        return apply_authoritative_changes(sorted(self.changed_paths), roots)


def mutation_context_for(
    root_or_roots: Path | list[Path],
) -> AuthoritativeMutationContext:
    return AuthoritativeMutationContext(repo_roots=_normalize_roots(root_or_roots))


def authoritative_callbacks_for(
    root_or_roots: Path | list[Path],
) -> tuple[AuthoritativeMutationContext, Callable[[Path], None]]:
    context = mutation_context_for(root_or_roots)
    return context, context.record_changed


def sync_refresh_for_roots(root_or_roots: Path | list[Path]) -> None:
    roots = _normalize_roots(root_or_roots)
    wait_for_write_queue_drain()
    version = _refresh_repo_now(roots)
    publish_background_refresh_completed(roots, full_refresh=True, changed_paths=[], version=version)


def refresh_caches_for_repo(root_or_roots: Path | list[Path]) -> None:
    sync_refresh_for_roots(root_or_roots)


def clear_caches_for_repo(root_or_roots: Path | list[Path]) -> None:
    paths = root_or_roots if isinstance(root_or_roots, list) else [root_or_roots]
    repo_roots = _infer_repo_roots_from_paths(paths)
    if not repo_roots:
        repo_roots = [path.resolve() for path in paths]
    apply_authoritative_changes(paths, repo_roots)


@dataclass(frozen=True)
class ResolvedRepo:
    roots: list[Path]

    @property
    def key(self) -> str:
        return roots_key(self.roots)

    @property
    def engagement_root(self) -> Path:
        return self.roots[0]
