"""The files a take-back may change, and giving a restored entity its relations back.

Shared by the two ways a promotion is taken back (`promotion_take_back`, `_take_back_matched`): the relations
that did not go along are restored the same way whichever promotion left them, and both acts are undone from
the same record of what the files held.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path

from src.application.modeling.promotion_provenance import RelationOriginal
from src.application.repo_path_helpers import all_model_roots
from src.domain.artifact_id import connection_id, stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.write.artifact_write._take_back_sources import Origin
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file
from src.infrastructure.write.artifact_write.relation_carry import CarriedRelation, carry_relations
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file_bytes
from src.infrastructure.write.artifact_write.staged_workspace import overlay_paths


@dataclass(slots=True)
class TakenBack:
    """One promotion taken back: where the artifact lies again, and what became of its relations."""

    artifact_id: str
    kind: str
    name: str
    reference_id: str
    restored_to: str
    origin: Origin
    relations_restored: list[str] = field(default_factory=list)
    stand_ins_removed: list[str] = field(default_factory=list)
    #: Relations that could not be restored, each with the reason: named, never silently lost.
    not_restored: list[dict[str, str]] = field(default_factory=list)
    removed_from_enterprise_checkout: bool = False


class Held:
    """What the files an act may change held before it, so the act can be undone exactly."""

    def __init__(self, engagement_root: Path) -> None:
        self._was: dict[Path, bytes | None] = {}
        for root in all_model_roots(engagement_root):
            for path in overlay_paths(root, [f"*{OUTGOING_SUFFIX}"]):
                self.hold(path)

    def hold(self, path: Path) -> Path:
        if path not in self._was:
            self._was[path] = path.read_bytes() if path.is_file() else None
        return path

    def current(self) -> dict[Path, bytes | None]:
        """What the held files hold now: to put back with `put` after looking at them as they were."""
        return {path: path.read_bytes() if path.is_file() else None for path in self._was}

    def altered(self) -> list[Path]:
        """The held files that no longer hold what they held before the act: what the index is told of."""
        return [path for path, now in self.current().items() if now != self._was[path]]

    def restore(self) -> list[Path]:
        """Put every held file back as it was before the act; the files this wrote."""
        return self.put(self._was)

    def put(self, state: dict[Path, bytes | None]) -> list[Path]:
        """Make each held file hold what `state` says (None: no file), writing only those that differ; the
        files this wrote."""
        wrote: list[Path] = []
        for path, wanted in state.items():
            now = path.read_bytes() if path.is_file() else None
            if now == wanted:
                continue
            wrote.append(path)
            if wanted is None:
                remove_file(path, missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_file_bytes(path, wanted)
        return wrote


@dataclass(slots=True)
class Act:
    """The repositories one act reads and changes, and what it has found out about them."""

    engagement_root: Path
    enterprise_root: Path
    tip: str
    file_of: Callable[[str], Path | None]
    reference_of: dict[str, str]
    taken_back_ids: frozenset[str]
    held: Held
    #: Whether the enterprise checkout stands on a branch a rejection closed, and is leaving it for `main`: in a
    #: dry run, which leaves it where it is, the act answers for the checkout it would leave the artifact in.
    leaving_the_branch: bool = False
    #: The enterprise artifacts whose references the act has removed, by stable id: what the notice named
    #: and is answered for.
    answered: set[str] = field(default_factory=set)

    def in_engagement(self, target: str) -> str | None:
        """How the engagement names `target` once the act is done: an artifact coming back by its own id,
        an enterprise artifact by the reference held for it, an engagement entity as it is; None for one
        the engagement does not hold."""
        short = stable_id(target)
        if short in self.taken_back_ids:
            return target
        if (reference := self.reference_of.get(short)) is not None:
            return reference
        return target if self.file_of(target) is not None else None


def restore_original(original: RelationOriginal, relations: Path, act: Act, taken: TakenBack) -> None:
    """Remove what stood for a relation that did not go along, and put the relation itself back."""
    owner_file = act.file_of(original.target)
    stood_in = {"rehome": original.connection_type, "downgrade": original.stand_in}.get(original.outcome, "")
    if owner_file is not None and stood_in:
        stand_in = connection_id(original.target, taken.reference_id, stood_in)
        carry_relations(
            owner_file.with_suffix(OUTGOING_SUFFIX), source_entity=original.target,
            carried=[CarriedRelation(stand_in, None)],
        )
        taken.stand_ins_removed.append(stand_in)
    add_relation(relations, dict(original.section), act, taken)


def add_relation(relations: Path, section: dict[str, object], act: Act, taken: TakenBack) -> None:
    """Add `section` to the restored entity's relations unless they state it already; a relation whose
    target the engagement no longer holds is named as not restored."""
    conn_type, stated_target = str(section["connection_type"]), str(section["target_entity"])
    target = act.in_engagement(stated_target)
    if target is None:
        not_restored(taken, conn_type, stated_target, "its target is no longer in this engagement")
        return
    stated = parse_outgoing_file(relations).connections if relations.is_file() else []
    if any(
        one["connection_type"] == conn_type and stable_id(str(one["target_entity"])) == stable_id(target)
        for one in stated
    ):
        return
    restored = connection_id(taken.artifact_id, target, conn_type)
    carry_relations(
        relations, source_entity=taken.artifact_id,
        carried=[CarriedRelation(restored, {**section, "target_entity": target})],
    )
    taken.relations_restored.append(restored)


def take_over_the_relations_of(reference: EntityRecord, relations: Path, act: Act, taken: TakenBack) -> None:
    """Give the restored entity what its reference came to own meanwhile, and remove the reference's file of
    them: the reference goes, and what it stated is the entity's to state."""
    of_reference = act.held.hold(reference.path.with_suffix(OUTGOING_SUFFIX))
    if not of_reference.is_file():
        return
    for section in parse_outgoing_file(of_reference).connections:
        add_relation(relations, section, act, taken)
    remove_file(of_reference)


def not_restored(taken: TakenBack, conn_type: str, target: str, reason: str) -> None:
    taken.not_restored.append(
        {"connection_id": connection_id(taken.artifact_id, target, conn_type), "reason": reason}
    )
