"""What a deletion does about content its writer cannot read that refers to what is being deleted.

A writer deletes an entity of their own. A relation in another space names it; a diagram there draws it.
The writer cannot see either, cannot remove either, and must not be stopped by either — or anyone could
pin an entity in place by referring to it from where its editors cannot look. Nor may the deletion leave
them pointing at nothing.

So the deletion maintains them: the relations into the entity that the writer cannot see are removed with
it, and the diagrams the writer cannot see that draw it are reconciled against the model once it is gone
— the element and what was drawn to it leave the picture. A diagram that this empties is kept: it is its
own space's to remove, and its verification says what is wrong with it to those who can read it. All of
it is reported as maintenance, so it is published with the deletion and not held to the writer's space,
and none of it is said back to the writer.

Where that cannot be done — a diagram of a kind that is not reconciled from the model and would go on
naming the entity, a reference of a kind that is not maintained — the deletion is refused in one fixed
sentence (`LeavesHiddenContentInconsistent`). What the writer *can* read and that still refers to the
entity is theirs to deal with first, and is named to them as it always was.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path

from src.application.artifacts.write_effects import LeavesHiddenContentInconsistent
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.artifact_id import stable_id
from src.infrastructure.write.artifact_write.single_write import left_referring, maintaining
from src.infrastructure.write.artifact_write.staged_workspace import materialize_directory_skeleton


@dataclass(frozen=True, slots=True)
class HiddenDependents:
    """What refers to an entity that its deleter cannot read."""

    #: (source, connection type) of each relation into the entity.
    relations: tuple[tuple[str, str], ...]
    diagrams: tuple[str, ...]
    #: References of a kind no deletion maintains.
    others: tuple[str, ...]

    def __bool__(self) -> bool:
        return bool(self.relations or self.diagrams or self.others)

    def refuse_what_no_deletion_maintains(self) -> None:
        if self.others:
            raise LeavesHiddenContentInconsistent


def hidden_dependents(
    whole: ArtifactRegistry, seen: ArtifactRegistry, artifact_id: str, *,
    diagrams: Callable[[ArtifactRegistry], list[str]], others: Callable[[ArtifactRegistry], list[str]],
) -> HiddenDependents:
    """What `whole` holds that refers to `artifact_id` and `seen` — the writer's reading of it — does not."""
    if whole is seen:
        return HiddenDependents((), (), ())

    def into(registry: ArtifactRegistry) -> set[tuple[str, str]]:
        return {
            (conn.source, conn.conn_type) for conn in registry.find_connections_for(artifact_id, direction="inbound")
            if stable_id(conn.source) != stable_id(artifact_id)
        }

    return HiddenDependents(
        relations=tuple(sorted(into(whole) - into(seen))),
        diagrams=tuple(sorted(set(diagrams(whole)) - set(diagrams(seen)))),
        others=tuple(sorted(set(others(whole)) - set(others(seen)))),
    )


@contextmanager
def _or_refused_in_the_fixed_sentence() -> Iterator[None]:
    """Whatever stops the maintenance of what the writer cannot see stops the write in the one sentence
    that says nothing of it. An operation's own refusal names what it was working on — a relation, a
    file, a diagram — and that is exactly what must not be said back."""
    try:
        yield
    except LeavesHiddenContentInconsistent:
        raise
    except Exception as hidden:  # noqa: BLE001 — every refusal of a maintained write, whatever its kind
        raise LeavesHiddenContentInconsistent from hidden


def remove_hidden_relations(
    hidden: HiddenDependents, *, repo_root: Path, whole: ArtifactRegistry, artifact_id: str,
    clear_repo_caches: Callable[[Path], None],
) -> None:
    """Remove the relations into the entity that its deleter cannot see. Before the entity goes."""
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415
    from src.infrastructure.verification.verifier_factory import build_artifact_verifier  # noqa: PLC0415

    from .connection_edit import remove_connection  # noqa: PLC0415 — imports this package's operations

    verifier = build_artifact_verifier(whole, catalogs=process_runtime_catalogs())
    with maintaining(), _or_refused_in_the_fixed_sentence():
        for source, connection_type in hidden.relations:
            removed = remove_connection(
                repo_root=repo_root, registry=whole, verifier=verifier, clear_repo_caches=clear_repo_caches,
                source_entity=source, target_entity=artifact_id, connection_type=connection_type, dry_run=False,
            )
            if not removed.wrote:
                raise LeavesHiddenContentInconsistent


def reconcile_hidden_diagrams(
    hidden: HiddenDependents, *, repo_root: Path, clear_repo_caches: Callable[[Path], None],
    still_referring: Callable[[ArtifactRegistry], list[str]],
) -> None:
    """Reconcile the diagrams that drew the entity and that its deleter cannot see. After the entity is
    gone, so that the reconcile finds it gone.

    `still_referring` is the question that found them, asked again of the repository as the reconcile
    left it. A diagram it still names cannot be made consistent by this write, and the write is refused —
    but for one the reconcile kept as it was because the entity was all it drew: that one is its own
    space's to remove, and its verification tells its readers what it refers to that is gone.
    """
    if not hidden.diagrams:
        return
    from src.application.artifacts.repository import ArtifactRepository  # noqa: PLC0415
    from src.application.artifacts.visibility import UNRESTRICTED  # noqa: PLC0415
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415 — imports this package
    from src.infrastructure.verification.verifier_factory import build_artifact_verifier  # noqa: PLC0415

    from .diagram_sync import refresh_diagram  # noqa: PLC0415 — imports this package's operations

    # A reconcile reads the model as the stage has it now, and an index of a stage needs its directories.
    materialize_directory_skeleton(repo_root)
    index = shared_artifact_index([repo_root])
    kept_whole: set[str] = set()
    with maintaining(), _or_refused_in_the_fixed_sentence():
        for diagram_id in hidden.diagrams:
            index.refresh()
            verifier = build_artifact_verifier(ArtifactRegistry(index), catalogs=process_runtime_catalogs())
            reconciled = refresh_diagram(
                repo_root=repo_root, store=ArtifactRepository(index, scope=UNRESTRICTED), verifier=verifier,
                clear_repo_caches=clear_repo_caches, artifact_id=diagram_id, dry_run=False,
            )
            if reconciled.wrote:
                continue
            if not (reconciled.verification or {}).get("valid"):
                raise LeavesHiddenContentInconsistent
            kept_whole.add(diagram_id)  # nothing would be left of it: the reconcile leaves it be
            left_referring(diagram_id)
        index.refresh()
        if set(still_referring(ArtifactRegistry(index))) & (set(hidden.diagrams) - kept_whole):
            raise LeavesHiddenContentInconsistent
