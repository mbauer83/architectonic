"""Shared server state and helper functions for GUI router modules."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

from src.application.modeling.enterprise_reference import through_proxy
from src.application.modeling.proposal_standing import PendingProposal, pending_reader, standing_reader
from src.application.modeling.stored_relationship_standing import RELATIONSHIP_STANDING, StandingOf, stored_standing
from src.application.repository_confinement import is_enterprise_owned, repository_path
from src.application.verification._issue_serialization import diagnostic_text, served_write_verification
from src.domain.baseline_standing import BASELINE_STANDING, BaselineStanding

if TYPE_CHECKING:
    from fastapi import HTTPException
else:
    try:
        from fastapi import HTTPException
    except ModuleNotFoundError:  # pragma: no cover - test env without GUI deps

        class HTTPException(Exception):
            def __init__(self, status_code: int, detail: str) -> None:
                self.status_code = status_code
                self.detail = detail
                super().__init__(detail)



from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import reader_scope
from src.application.runtime_catalogs import RuntimeCatalogs
from src.domain.ontology_representation.artifact_types import (
    ConnectionRecord,
    DiagramRecord,
    EntityRecord,
)
from src.infrastructure.artifact_index import notify_paths_changed
from src.infrastructure.artifact_index.coordination import publish_authoritative_mutation
from src.infrastructure.rest.routers import _served
from src.infrastructure.verification.verifier_factory import build_artifact_verifier
from src.infrastructure.viewpoint_declarations import with_effective_viewpoints


# What is served is held by `_served`, and read here for the engagement the current unit of work is
# about. This module keeps no state of its own.
def init_state(
    repo: ArtifactRepository,
    repo_root: Path,
    enterprise_root: Path | None,
    *,
    admin_mode: bool = False,
    read_only: bool = False,
    name: str | None = None,
) -> None:
    """Serve this engagement, and no other. `name` is what its addresses call it."""
    _served.serve(_served.ServedEngagement(
        name or repo_root.resolve().parent.name, repo, repo_root, enterprise_root, admin_mode, read_only,
    ))


def is_admin_mode() -> bool:
    served = _served.current()
    return served is not None and served.admin_mode


def is_read_only() -> bool:
    served = _served.current()
    return served is not None and served.read_only


def get_repo() -> ArtifactRepository:
    repo = whole_repo()
    if repo is None:
        if _served.served():
            # Something is served, and this request is about none of it: its address names no engagement
            # where there are several, or names one that is not served.
            raise HTTPException(404, "Not found")
        raise HTTPException(500, "Repository not initialized")
    return repo.read_as(reader_scope())


def whole_repo() -> ArtifactRepository | None:
    """The served repository as the system itself reads it, whoever is asking: for a caller that keeps what
    it is handed, and scopes each read of its own."""
    served = _served.current()
    return served.repo if served is not None else None


def maybe_get_repo() -> ArtifactRepository | None:
    repo = whole_repo()
    return repo.read_as(reader_scope()) if repo is not None else None


def maybe_engagement_root() -> Path | None:
    """Return the engagement repository root, or None if not initialised."""
    served = _served.current()
    return served.root if served is not None else None


def maybe_enterprise_root() -> Path | None:
    """Return the enterprise repository root, or None if not configured."""
    served = _served.current()
    return served.enterprise_root if served is not None else None


def configured_roots() -> list[Path]:
    return [root.resolve() for root in (maybe_engagement_root(), maybe_enterprise_root()) if root is not None]


def is_global(path: Path) -> bool:
    return is_enterprise_owned(path, maybe_enterprise_root())


def baseline_standing_reader() -> Callable[[str], BaselineStanding]:
    """The served repository's standing reader. The answer lives in application; this supplies the
    repository, which is the only thing REST knows that the resolver does not."""
    return standing_reader(maybe_get_repo())


def pending_change_reader() -> Callable[[str], tuple[PendingProposal, ...]]:
    """The served repository's live changes, for a read that composes them over the baseline."""
    return pending_reader(maybe_get_repo())


def entity_to_summary(
    e: EntityRecord,
    conn_counts: dict[str, tuple[int, int, int]] | None = None,
    *,
    standing: BaselineStanding,
) -> dict[str, Any]:
    d: dict[str, Any] = {
        "artifact_id": e.artifact_id,
        "artifact_type": e.artifact_type,
        "name": e.name,
        "version": e.version,
        "status": e.status,
        "domain": e.domain,
        "subdomain": e.subdomain,
        "is_global": is_global(e.path),
        "group": e.group,
        "specializations": list(e.specializations),
        "last_updated": e.last_updated,
        # Keyword-only and required above, so a caller cannot build a summary that stays silent about
        # local changes. `is_global` sits two lines up as the counter-example: declared optional, and
        # two of its three serialisers omit it.
        BASELINE_STANDING: standing.to_mapping(),
    }
    if e.host_diagram_id is not None:
        d["host_diagram_id"] = e.host_diagram_id
    if conn_counts is not None:
        inc, sym, out = conn_counts.get(e.artifact_id, (0, 0, 0))
        d["conn_in"] = inc
        d["conn_sym"] = sym
        d["conn_out"] = out
    return d


def build_conn_counts(repo: ArtifactRepository) -> dict[str, tuple[int, int, int]]:
    return repo.connection_counts()


def build_conn_counts_for_entities(repo: ArtifactRepository, entity_ids: list[str]) -> dict[str, tuple[int, int, int]]:
    return repo.connection_counts_for_entities(entity_ids)


def resolve_gar(artifact_id: str) -> tuple[str, bool]:
    """If artifact_id is a GAR, return (global_artifact_id, True); else (artifact_id, False)."""
    repo = whole_repo()
    return (artifact_id, False) if repo is None else through_proxy(artifact_id, repo)


def connection_to_dict(c: ConnectionRecord, standing_of: StandingOf) -> dict[str, Any]:
    """A connection with both ends as a reader names them: an end at a promoted element's proxy is shown as the
    enterprise element it stands for. The target's proxy stays named in `gar_artifact_id`, which the GUI reads
    to address the proxy-backed relation. *standing_of* is the connection catalogue's classification, by which
    the row says whether the relationship is direct or derived."""
    repo = whole_repo()
    resolved_source, _source_via_gar = resolve_gar(c.source)
    resolved_target, via_gar = resolve_gar(c.target)
    src_name = resolved_source
    tgt_name = resolved_target
    if repo is not None:
        src_rec = repo.get_entity(resolved_source)
        tgt_rec = repo.get_entity(resolved_target)
        if src_rec is not None and src_rec.name:
            src_name = src_rec.name
        if tgt_rec is not None and tgt_rec.name:
            tgt_name = tgt_rec.name
    d: dict[str, Any] = {
        "artifact_id": c.artifact_id,
        "source": resolved_source,
        "target": resolved_target,
        "conn_type": c.conn_type,
        "version": c.version,
        "status": c.status,
        "content_text": c.content_text,
        "associated_entities": list(c.associated_entities),
        "src_multiplicity": c.src_multiplicity,
        "tgt_multiplicity": c.tgt_multiplicity,
        "specializations": list(c.specializations),
        "metadata": dict(c.attributes),
        "source_name": src_name,
        "target_name": tgt_name,
        RELATIONSHIP_STANDING: (
            stored_standing(standing_of, repo, c.source, c.target, c.conn_type) if repo is not None else None
        ),
    }
    if via_gar:
        d["gar_artifact_id"] = c.target
    return d


def diagram_to_summary(d: DiagramRecord, *, standing: BaselineStanding) -> dict[str, Any]:
    return {
        "artifact_id": d.artifact_id,
        "name": d.name,
        "diagram_type": d.diagram_type,
        "version": d.version,
        "status": d.status,
        "group": d.group,
        "is_global": is_global(d.path),
        "last_updated": d.last_updated,
        BASELINE_STANDING: standing.to_mapping(),
    }


def get_write_deps(catalogs: RuntimeCatalogs) -> tuple[Path, Any, Any]:
    """Return (engagement_root, registry, verifier). Registry spans both repos.

    ``catalogs`` is a parameter, not a lookup. Every one of these twenty-nine call sites is a request
    handler, so the catalogs a test overrode through ``runtime_catalogs_dependency`` reached every
    *read* and no write at all — the write path built its own from process state, which is the shape
    of the ``E180`` defect: the process catalogue's viewpoints are the module starter library and read
    no repository, so a diagram applying a definition you had just saved failed verification
    permanently. Reloading the viewpoints here fixed that one catalogue; taking the catalogs from the
    caller is what stops the next divergence between what a handler reads and what it writes against.
    """
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry
    from src.infrastructure.artifact_index import combined_artifact_index, shared_artifact_index

    repo_root, enterprise_root = maybe_engagement_root(), maybe_enterprise_root()
    if repo_root is None:
        raise HTTPException(500, "Repository not initialized")
    index = (
        combined_artifact_index(repo_root, enterprise_root)
        if enterprise_root is not None
        else shared_artifact_index(repo_root)
    )
    registry = ArtifactRegistry(index)
    # Viewpoints reloaded for these roots, the same way every read surface resolves a slug. The
    # process catalog's viewpoints are the module-shipped starter library only, so a diagram or
    # matrix applying a repo-authored definition failed verification with `E180 Unknown viewpoint
    # slug` — permanently, not until a restart.
    effective = with_effective_viewpoints(catalogs, _write_catalog_roots(repo_root, enterprise_root))
    return repo_root, registry, build_artifact_verifier(registry, catalogs=effective)


def _write_catalog_roots(repo_root: Path | None, enterprise_root: Path | None) -> list[Path]:
    """The roots whose viewpoint declarations a write must see, engagement last.

    Merge order is tier order: an engagement definition overrides an enterprise one of the same
    slug, exactly as ``load_effective_viewpoint_catalog`` composes them for reads. Either root may
    be absent — the admin surface runs without an engagement, the ordinary one without an
    enterprise — and a deployment configuring neither is already refused before this is reached.
    """
    return [root for root in (enterprise_root, repo_root) if root is not None]


def get_admin_write_deps(catalogs: RuntimeCatalogs) -> tuple[Path, Any, Any]:
    """Return (enterprise_root, registry, verifier) for admin-mode writes.

    Raises 403 when admin mode is not enabled, 500 when enterprise root is
    not configured.  Registry spans both repos so cross-repo entity references
    in outgoing files validate correctly.
    """
    if not is_admin_mode():
        raise HTTPException(403, "Admin mode is not enabled")
    return enterprise_write_deps(catalogs)


def enterprise_write_deps(catalogs: RuntimeCatalogs) -> tuple[Path, Any, Any]:
    """The same three, without asking whether admin mode is on.

    Which authority may write the enterprise repository is decided by the *intent* the call site
    passes to `authorized_write`, not by who can assemble a registry. Admin authoring is one such
    authority and asks above; submitting a proposed change is the other, and is exactly the case
    B67 exists for — a deployment that is not in admin mode. Bundling the gate with the dependencies
    would have left that caller reaching past `admin_ops` for a writer that took a root, which is
    the workaround this project refuses by name.
    """
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry
    from src.config.workspace_paths import resolve_mount
    from src.infrastructure.artifact_index import combined_artifact_index, shared_artifact_index

    enterprise_root, repo_root = maybe_enterprise_root(), maybe_engagement_root()
    if enterprise_root is None:
        raise HTTPException(500, "Enterprise repository not configured")
    index = (
        combined_artifact_index(repo_root, enterprise_root)
        if repo_root is not None
        else shared_artifact_index([resolve_mount(enterprise_root, scope="enterprise")])
    )
    registry = ArtifactRegistry(index)
    # Same reload as the engagement write path: an enterprise-tier write may apply an
    # enterprise-authored viewpoint, which the process catalog also does not hold.
    effective = with_effective_viewpoints(catalogs, _write_catalog_roots(repo_root, enterprise_root))
    return enterprise_root, registry, build_artifact_verifier(registry, catalogs=effective)


def clear_caches(path: Path | list[Path]) -> None:
    repo = whole_repo()
    if repo is not None:
        changed_paths = path if isinstance(path, list) else [path]
        # notify_paths_changed (not repo.apply_file_changes) updates every live cached
        # ArtifactIndex singleton whose mounts overlap these paths — not just this REST
        # layer's own engagement+enterprise-combined index. MCP write tools resolve a
        # narrower, engagement-only index for the same physical repo; without this broadcast
        # their existence checks (e.g. artifact_delete_entity) would keep serving stale state
        # for anything created/changed through the GUI until a manual admin reindex.
        notify_paths_changed(changed_paths)
        version = repo.read_model_version()
        roots = configured_roots()
        if roots:
            publish_authoritative_mutation(roots, changed_paths=changed_paths, version=version)


def refresh_now() -> None:
    repo = whole_repo()
    if repo is not None:
        repo.refresh()


def _refusal(code: Any, message: str) -> Any:
    """One refused write, as the client receives it.

    Both channels arrive here. The authorization policy raises ``MutationRejected`` with a typed
    denial; the workspace gate raises ``GateRejected`` with a block reason from the same vocabulary.
    They were translated separately — the policy's code used only to choose 423 over 403 and then
    discarded, the gate's reason interpolated into prose — so a client could not tell "the workspace
    is read-only" from "a sync is running" from "the remote is unreachable" without matching on
    English, and `DenialDetails.reason_code` arrived carrying a copy of the envelope's own generic
    code. Its docstring says what it is for: *a client branches on `reason_code`*.

    Retryability is asked of the vocabulary rather than decided here, so the status and the flag
    cannot disagree.
    """
    from src.application.mutation_authorization import is_retryable
    from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails

    retryable = is_retryable(code)
    return ApiError(
        423 if retryable else 403,
        "write_rejected" if retryable else "forbidden",
        f"Write rejected: {message}",
        DenialDetails(reason_code=code, retryable=retryable),
    )


def authorized_write(operation_id: str, fn: Any, /, *args: Any, **kwargs: Any) -> Any:
    """Execute a repository mutation through the authorized mutation executor.

    ``operation_id`` is the handler's identity in the route-policy manifest — the only way a REST
    handler reaches the write queue and gate. An **operation id, not a path**: the path is what a
    rename changes, and a handler holding a stale path failed its write closed with nothing red in
    the suite. Denials surface with the ordinary REST write status (423 retryable, 403 forbidden).
    """
    from src.application.mutation_authorization import MutationRejected
    from src.infrastructure.rest.routers.rest_mutation_manifest import build_rest_request
    from src.infrastructure.workspace.mutation_gate import GateRejected
    from src.infrastructure.write.mutation_executor_registry import mutation_executor

    request = build_rest_request(operation_id)
    try:
        return mutation_executor().run(
            request, lambda: fn(*args, **kwargs), operation_name=fn.__name__, operation_id=operation_id,
        )
    except MutationRejected as exc:
        raise _refusal(exc.denial.code, exc.denial.message) from exc
    except GateRejected as exc:
        raise _refusal(exc.reason, str(exc.reason)) from exc


async def authorized_write_async(operation_id: str, fn: Any, /, *args: Any, **kwargs: Any) -> Any:
    """Async variant of ``authorized_write`` for coroutine handlers: awaits the queued
    write without blocking the event loop."""
    import asyncio

    from src.application.mutation_authorization import MutationRejected
    from src.infrastructure.rest.routers.rest_mutation_manifest import build_rest_request
    from src.infrastructure.workspace.mutation_gate import GateRejected
    from src.infrastructure.write.mutation_executor_registry import mutation_executor

    request = build_rest_request(operation_id)
    try:
        future = mutation_executor().submit(
            request, lambda: fn(*args, **kwargs), operation_name=fn.__name__, operation_id=operation_id,
        )
        return await asyncio.wrap_future(future)
    except MutationRejected as exc:
        raise _refusal(exc.denial.code, exc.denial.message) from exc
    except GateRejected as exc:
        raise _refusal(exc.reason, str(exc.reason)) from exc


def write_result_to_dict(result: Any) -> dict[str, Any]:
    roots = configured_roots()
    return {
        "wrote": bool(result.wrote),
        "path": repository_path(result.path, roots),
        "artifact_id": result.artifact_id,
        "content": result.content,
        "warnings": [diagnostic_text(warning, roots) for warning in result.warnings],
        "verification": served_write_verification(result.verification, roots),
    }


def get_both_roots() -> tuple[Path, Path]:
    repo_root, enterprise_root = maybe_engagement_root(), maybe_enterprise_root()
    if repo_root is None or enterprise_root is None:
        raise HTTPException(500, "Both engagement and enterprise repos must be initialized")
    return repo_root, enterprise_root
