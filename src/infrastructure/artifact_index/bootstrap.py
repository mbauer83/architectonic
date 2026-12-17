from __future__ import annotations

import threading
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.repository_confinement import is_within
from src.config.workspace_paths import resolve_mount
from src.domain.ontology_representation.artifact_types import RepoMount

from .combined_index import CombinedArtifactView

if TYPE_CHECKING:
    from .service import ArtifactIndex


def normalize_mounts(repo_root: Path | list[Path] | list[RepoMount]) -> list[RepoMount]:
    if isinstance(repo_root, Path):
        mounts: list[RepoMount] = [resolve_mount(repo_root)]
    else:
        mounts = [m if isinstance(m, RepoMount) else resolve_mount(m) for m in repo_root]
    roots = [m.root for m in mounts]
    if len(set(map(str, roots))) != len(roots):
        raise ValueError("Duplicate repo root in ArtifactIndex mounts")
    mounts.sort(key=lambda m: str(m.root.resolve()))
    return mounts


def service_key(mounts: list[RepoMount]) -> str:
    return "|".join(sorted(f"{m.scope}:{m.root.resolve()}" for m in mounts))


_services: dict[str, "ArtifactIndex"] = {}
_services_mu = threading.Lock()
_combined_views: dict[str, CombinedArtifactView] = {}
_combined_views_mu = threading.Lock()


def forget_shared_index(index: object) -> None:
    """Drop a closed index from the caches, so the next caller is given a live one.

    **A cache that hands out a closed index is how a run hangs.** These maps are process-global and
    keyed by root: every caller for a root gets the same instance, and nothing noticed when one
    holder closed it. The next read then waited on a connection pool that had been drained and would
    never be refilled — silently, forever, inside whichever test asked next.

    Closing stays exactly what it says: release these connections now. What changes is that the
    instance stops being handed out afterwards, which is the only reading under which both a
    deterministic `close()` and a shared cache can be true at once.

    By identity rather than by key, because the closer holds the instance and not the mounts it was
    filed under, and a key recomputed here would be a second spelling of `service_key`.
    """
    with _services_mu:
        for key, service in list(_services.items()):
            if service is index:
                del _services[key]
    with _combined_views_mu:
        for key, view in list(_combined_views.items()):
            if view is index:
                del _combined_views[key]


def close_shared_indexes_under(directory: Path) -> int:
    """Close and forget every shared index of a root inside `directory`; answers how many there were.

    For a directory that is about to be removed — a transaction's staging tree. An operation running
    in a stage may ask for the index of its root, and the cache files that under a root nobody will
    name again: without this each transaction left one index, with its store, for the life of the
    process, and every later change notification visited all of them.
    """
    def lies_inside(index: "ArtifactIndex | CombinedArtifactView") -> bool:
        return any(is_within(root, directory) for root in index.repo_roots)

    with _services_mu:
        doomed = [service for service in _services.values() if lies_inside(service)]
    with _combined_views_mu:
        for key in [key for key, view in _combined_views.items() if lies_inside(view)]:
            del _combined_views[key]
    for service in doomed:
        service.close()
    return len(doomed)


def get_shared_index(factory: type["ArtifactIndex"], repo_root: Path | list[Path] | list[RepoMount]) -> "ArtifactIndex":
    mounts = normalize_mounts(repo_root)
    if len(mounts) != 1:
        raise ValueError("get_shared_index only accepts one physical repo root")
    key = service_key(mounts)
    with _services_mu:
        service = _services.get(key)
        if service is None:
            service = factory(mounts)
            _services[key] = service
        return service


def held_shared_index(repo_root: Path) -> "ArtifactIndex | None":
    """The shared index of the one repository at *repo_root*, where this process holds one; None where it
    holds none. Asking builds nothing: for a caller that keeps an index current, which has nothing to keep
    current where nobody built one — a later build reads the files as they are."""
    key = service_key(normalize_mounts(repo_root))
    with _services_mu:
        return _services.get(key)


def get_combined_index(
    factory: type["ArtifactIndex"],
    engagement_root: Path,
    enterprise_root: Path,
) -> CombinedArtifactView:
    engagement = resolve_mount(engagement_root, scope="engagement")
    enterprise = resolve_mount(enterprise_root, scope="enterprise")
    if engagement.root == enterprise.root:
        raise ValueError("Combined artifact index requires distinct engagement and enterprise roots")
    key = service_key([engagement, enterprise])
    with _combined_views_mu:
        view = _combined_views.get(key)
        if view is None:
            view = CombinedArtifactView(
                get_shared_index(factory, [engagement]),
                get_shared_index(factory, [enterprise]),
            )
            _combined_views[key] = view
        return view


def notify_paths_changed(paths: list[Path]) -> None:
    """Notify all loaded indexes of changed paths for incremental re-indexing.

    Called synchronously by write operations so the index is immediately consistent
    without waiting for the background refresh queue.
    """
    resolved = [p.resolve() for p in paths]
    with _services_mu:
        active = list(_services.values())
    for idx in active:
        roots = [m.root.resolve() for m in idx.repo_mounts]
        relevant = [p for p in resolved if any(p == r or str(p).startswith(str(r) + "/") for r in roots)]
        if relevant:
            idx.apply_file_changes(relevant)
