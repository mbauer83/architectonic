"""Reconciling the diagrams a deletion leaves naming what it removed: the one reconcile every deletion uses.

A batch deletion with `auto_sync_diagrams` and a relation deleted on its own both leave diagrams that
record what the model no longer holds. Each is brought back into line by its own refresh — the reconcile
for a diagram the model reconciles, a re-projection for a scope-bound one — and every diagram reconciled
is answered and recorded, whether or not the refresh wrote it: a diagram the refresh could not settle — a
hand-laid body that still draws what was deleted — is written by nobody, and the deletion that asked must
still judge it.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.infrastructure.write.artifact_write._sync_helpers import LookupStore
from src.infrastructure.write.artifact_write.boundary import assert_engagement_write_root
from src.infrastructure.write.artifact_write.diagram_sync import refresh_diagram
from src.infrastructure.write.artifact_write.types import SyncDiagramToModelResult


def reconcile_diagrams(
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    diagram_ids: list[str],
    dry_run: bool,
    reconciled: set[Path],
    store_factory: Callable[[], LookupStore] | None = None,
    assert_write_root: Callable[[Path], None] = assert_engagement_write_root,
    heard: list[SyncDiagramToModelResult] | None = None,
) -> list[dict[str, object]]:
    """Reconcile each of *diagram_ids*, adding the file of every one of them to *reconciled*.

    Every one, not only those the sync wrote: a deletion verifies what it reconciled, and a diagram the
    sync could not bring into line — a hand-laid body that still draws what was deleted — is written by
    nobody and would otherwise go unverified while the deletion reports itself valid. *assert_write_root*
    admits the repository the diagrams are written in: an engagement's, or the enterprise's on the admin path.
    *heard*, where given, gains each refresh's own result, for a deletion that answers what was said of each.
    """
    actions: list[dict[str, object]] = []
    for diagram_id in sorted(set(diagram_ids)):
        if store_factory is not None:
            store = store_factory()
        else:
            from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415 — imports this package

            store = ArtifactRepository(shared_artifact_index([repo_root]), scope=UNRESTRICTED)
        result = refresh_diagram(
            repo_root=repo_root,
            store=store,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=diagram_id,
            dry_run=dry_run,
            assert_write_root=assert_write_root,
        )
        reconciled.add(result.path.resolve())
        if heard is not None:
            heard.append(result)
        actions.append(
            {
                "artifact_id": diagram_id,
                "wrote": result.wrote,
                "body_kept": result.body_kept,
                "deleted_diagram": result.deleted_diagram,
                "removed_entity_ids": result.removed_entity_ids,
                "removed_connection_ids": result.removed_connection_ids,
            }
        )
    return actions
