"""Deleting a relation from the model takes it out of every diagram that draws it, in the same write.

A diagram that records a relation the model no longer holds names nothing, and the verifier says so
(E302, E317). The removal used to leave each one that way and say nothing of it. Now the deletion
reconciles every diagram that draws the relation once it is gone — the reconcile a batch deletion runs
with `auto_sync_diagrams` (`diagram_reconcile`) — and publishes them with it. The elements stay drawn,
even one that loses its last relation: a reconcile takes out of a picture what the model no longer
holds, and the elements are still held.

The diagrams are maintenance (`maintaining`): files the product rewrites to keep the model consistent
with the write, not the change the writer asked for. The answer names those its writer can read. One the
reconcile cannot settle — a hand-laid body, which a re-sync keeps as drawn — refuses the deletion and
nothing is written: one the writer can read is named in the refusal, one they cannot is refused in the
sentence that names nothing (`LeavesHiddenContentInconsistent`).

The diagrams it redraws are those of the repository it writes. A relation of the enterprise repository
may also be drawn by an engagement's diagram, which a write to the enterprise cannot redraw: while one does,
the removal is refused, naming it, as deleting an entity is refused while a diagram draws it (B201, owner's
option (a)). The engagement's own diagrams take a relation out first.

A dry run is the write, made in its stage and published nowhere
(`published_through_a_transaction_previewed_in_its_stage`), so it answers the diagrams and refuses as the
write would.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from src.application.artifacts.write_effects import LeavesHiddenContentInconsistent
from src.application.repository_confinement import is_within
from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.domain.artifact_id import connection_id, stable_id

from ._sync_helpers import LookupStore
from .boundary import assert_engagement_write_root
from .connection_edit import remove_connection
from .diagram_reconcile import reconcile_diagrams
from .single_write import (
    live_root_of_a_single_write,
    maintaining,
    published_through_a_transaction_previewed_in_its_stage,
    whole_registry,
)
from .staged_state import StagedStore
from .types import WriteResult


@dataclass(frozen=True, slots=True)
class RedrawnDiagram:
    """A diagram the deletion takes the relation out of."""

    artifact_id: str
    name: str


@dataclass(frozen=True)
class ConnectionRemovalResult(WriteResult):
    """A relation's removal, and the diagrams its writer can read that it takes the relation out of."""

    redrawn_diagrams: tuple[RedrawnDiagram, ...] = field(default_factory=tuple)


def _drawing(registry: ArtifactRegistry, relation: str) -> dict[str, str]:
    """The diagrams of `registry` that record `relation`, by id, with their names."""
    return {diagram.artifact_id: diagram.name for diagram in registry.diagrams_referencing_artifact(relation)}


def _drawn_in_another_repository(
    registry: ArtifactRegistry, relation: str, repo_root: Path,
) -> dict[str, str]:
    """The diagrams of `registry` that record `relation` and are stored outside the repository at `repo_root`
    (a write's stage, or the live repository it overlays), by id, with their names."""
    here = [root for root in (repo_root, live_root_of_a_single_write(repo_root)) if root is not None]
    return {
        diagram.artifact_id: diagram.name for diagram in registry.diagrams_referencing_artifact(relation)
        if not any(is_within(Path(diagram.path), root) for root in here)
    }


def _refuse_what_another_repository_draws(elsewhere: dict[str, str], seen: dict[str, str], relation: str) -> None:
    if set(elsewhere) - set(seen):
        raise LeavesHiddenContentInconsistent
    if elsewhere:
        named = "\n".join(f"- {diagram} ({elsewhere[diagram]})" for diagram in sorted(elsewhere))
        raise ValueError(
            f"Cannot delete the relation {relation} from the model: diagrams of another repository draw it, and "
            f"this write cannot redraw them:\n{named}\nTake it out of their drawings first. Nothing was changed."
        )


def _unsettled(registry: ArtifactRegistry, relation: str, reconciled: list[str]) -> set[str]:
    """Those of `reconciled` that still record `relation` as the reconcile left them."""
    still = {stable_id(diagram.artifact_id) for diagram in registry.diagrams_referencing_artifact(relation)}
    return {diagram for diagram in reconciled if stable_id(diagram) in still}


def _refuse_what_stays_drawn(unsettled: set[str], seen: dict[str, str], relation: str) -> None:
    if unsettled - set(seen):
        raise LeavesHiddenContentInconsistent
    if unsettled:
        named = "\n".join(f"- {diagram} ({seen[diagram]})" for diagram in sorted(unsettled))
        raise ValueError(
            f"Cannot delete the relation {relation} from the model: these diagrams keep drawing it through a "
            f"re-sync, as a diagram laid out by hand keeps its body:\n{named}\nTake it out of their drawings "
            "first. Nothing was changed."
        )


@published_through_a_transaction_previewed_in_its_stage
def delete_connection_from_the_model(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    source_entity: str,
    target_entity: str,
    connection_type: str,
    dry_run: bool,
    assert_write_root: Callable[[Path], None] = assert_engagement_write_root,
) -> ConnectionRemovalResult:
    """Remove the relation, and take it out of every diagram that draws it, in the repository
    *assert_write_root* admits: an engagement's, or the enterprise's on the admin path.

    `dry_run` is the transaction's: a dry run reaches here as the write, in a stage nothing publishes.
    """
    whole = whole_registry(registry)
    relation = connection_id(source_entity, target_entity, connection_type)
    seen = _drawing(registry, relation)
    elsewhere = _drawn_in_another_repository(whole, relation, repo_root)
    _refuse_what_another_repository_draws(elsewhere, seen, relation)
    drawing = {diagram: name for diagram, name in _drawing(whole, relation).items() if diagram not in elsewhere}
    removed = remove_connection(
        repo_root=repo_root, registry=registry, verifier=verifier, clear_repo_caches=clear_repo_caches,
        source_entity=source_entity, target_entity=target_entity, connection_type=connection_type,
        dry_run=dry_run, assert_write_root=assert_write_root,
    )
    if not drawing or not removed.wrote:
        return _answered(removed, ())
    with maintaining():
        # Over the stage as the removal left it, as a batch verifies after applying: the registry the
        # stage opened with read the repository before anything was written into it.
        actions = reconcile_diagrams(
            repo_root=repo_root, verifier=verifier.over(_as_it_stands(whole)), clear_repo_caches=clear_repo_caches,
            diagram_ids=sorted(drawing), dry_run=False, reconciled=set(), store_factory=_staged_store_of(whole),
            assert_write_root=assert_write_root,
        )
    _refuse_what_stays_drawn(_unsettled(_as_it_stands(whole), relation, sorted(drawing)), seen, relation)
    redrawn = tuple(
        RedrawnDiagram(str(action["artifact_id"]), seen[str(action["artifact_id"])])
        for action in actions if action["wrote"] and str(action["artifact_id"]) in seen
    )
    return _answered(removed, redrawn)


def _staged_store_of(whole: ArtifactRegistry) -> Callable[[], LookupStore] | None:
    """What the reconcile reads the model from: the stage as it stands at each diagram, which holds the
    removal and every diagram reconciled before. Outside a stage there is none, and the reconcile indexes
    the repository it is given."""
    store = whole.store
    return store.as_it_stands if isinstance(store, StagedStore) else None


def _as_it_stands(whole: ArtifactRegistry) -> ArtifactRegistry:
    store = whole.store
    return ArtifactRegistry(store.as_it_stands()) if isinstance(store, StagedStore) else whole


def _answered(removed: WriteResult, redrawn: tuple[RedrawnDiagram, ...]) -> ConnectionRemovalResult:
    return ConnectionRemovalResult(
        removed.wrote, removed.path, removed.artifact_id, removed.content, removed.warnings, removed.verification,
        removed.content_is_the_file, redrawn,
    )
