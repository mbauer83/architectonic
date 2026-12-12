"""Taking the rejected promotions of one notice back into the engagement that made them.

A promotion replaced each artifact with a reference to its enterprise copy. Once a reviewer has rejected the
copy it will not reach `main`, and the reference stands for nothing. Taking back is the inverse of the
promotion, for every promotion the notice names, in one act:

* the artifact is restored from the tip of the rejected branch to the place it lay (`_take_back_sources`);
* its relations are those the branch holds, named as the engagement names their targets, and the originals
  of the relations that did not go along — the relation re-homed with an engagement entity comes home, the
  association a relation was downgraded to is removed for the relation itself, a relation left behind
  returns;
* every relation that names the reference names the artifact again (`retarget_outgoing_references`, the one
  reader of a relation's target);
* the reference is removed, and the artifact leaves the enterprise checkout where that still holds it.

Both trees are verified whole afterwards. A finding the act introduced undoes all of it; so does a dry run,
which answers what the act would do, verified. A relation that cannot be restored — its target is gone — is
named in the answer and does not refuse the act. The answer also says whether the act leaves nothing on the
notice (`notice_dismissed`), which is for whoever shows the notice to act on (`change_notice_store`).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.change_notices import ChangeNotice
from src.application.modeling.enterprise_reference import GLOBAL_ARTIFACT_REFERENCE_TYPE, references_by_target
from src.application.modeling.promotion_provenance import RelationOriginal
from src.application.modeling.review_units import DecidedChange
from src.application.repo_path_helpers import all_model_roots
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.artifact_id import connection_id, parse_connection_id, stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.repository.connection_declaration import ConnectionDeclaration
from src.infrastructure.artifact_index import notify_paths_changed, shared_artifact_index
from src.infrastructure.git.git_history_reads import text_at
from src.infrastructure.write.artifact_write._promote_file_ops import retarget_outgoing_references, rewrite_outgoing
from src.infrastructure.write.artifact_write._take_back_sources import (
    Origin,
    RejectedPromotion,
    RestoreSource,
    relations_path,
    restore_source,
)
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_file, parse_outgoing_text
from src.infrastructure.write.artifact_write.relation_carry import CarriedRelation, carry_relations
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file, write_file_bytes
from src.infrastructure.write.artifact_write.staged_workspace import overlay_paths
from src.infrastructure.write.artifact_write.verify import collect_verification_errors

_TAKEN_BACK_KINDS = ("entity", "document", "diagram")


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


@dataclass(slots=True)
class TakeBackReport:
    notice_id: str
    dry_run: bool
    executed: bool = False
    taken_back: list[TakenBack] = field(default_factory=list)
    #: Rejected artifacts of the notice nothing was done for, each with the reason.
    skipped: list[dict[str, str]] = field(default_factory=list)
    verification_errors: list[str] = field(default_factory=list)
    #: Whether the notice goes with the act, because every rejection it names is a promotion taken back;
    #: in a dry run, whether it would.
    notice_dismissed: bool = False

    def row(self) -> dict[str, object]:
        """The report as every surface answers it."""
        return asdict(self)


class _Held:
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

    def restore(self) -> None:
        for path, was in self._was.items():
            now = path.read_bytes() if path.is_file() else None
            if now == was:
                continue
            if was is None:
                remove_file(path, missing_ok=True)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                write_file_bytes(path, was)


@dataclass(slots=True)
class _Act:
    """The repositories one act reads and changes, and what it has found out about them."""

    engagement_root: Path
    enterprise_root: Path
    tip: str
    file_of: Callable[[str], Path | None]
    reference_of: dict[str, str]
    taken_back_ids: frozenset[str]
    held: _Held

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


def take_back_promotions(
    repo: ArtifactRepository, notice: ChangeNotice, *, dry_run: bool = True,
) -> TakeBackReport:
    """Take every rejected promotion `notice` names back into the engagement, or say what that would do."""
    report = TakeBackReport(notice_id=notice.notice_id, dry_run=dry_run)
    engagement_root = next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)
    enterprise_root = repo.enterprise_root
    if engagement_root is None or enterprise_root is None:
        raise ValueError("Taking a promotion back needs an engagement and an enterprise repository.")

    index = shared_artifact_index(engagement_root)
    index.refresh()
    held_references = references_by_target(
        ArtifactRepository(index, scope=UNRESTRICTED).list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE)
    )
    promotions = [
        RejectedPromotion(change, reference)
        for change, rejected_as in notice.rejected
        if rejected_as == "promotion" and change.key.kind in _TAKEN_BACK_KINDS
        and (reference := _why_not(change.key.artifact_id, change.status, held_references, report)) is not None
    ]
    if not promotions:
        return report

    registry = ArtifactRegistry(index)
    taking_back = frozenset(stable_id(one.artifact_id) for one in promotions)
    act = _Act(
        engagement_root=engagement_root, enterprise_root=enterprise_root, tip=notice.decision.tip,
        file_of=registry.find_file_by_id,
        reference_of={
            stable_id(target): record.artifact_id for target, record in held_references.items()
            if stable_id(target) not in taking_back
        },
        taken_back_ids=taking_back, held=_Held(engagement_root),
    )
    before = _errors(act)
    try:
        for promotion in promotions:
            _take_back(promotion, act, report)
        notify_paths_changed([engagement_root, enterprise_root])
        report.verification_errors = [error for error in _errors(act) if error not in before]
        report.notice_dismissed = not report.verification_errors and _leaves_nothing(notice, report)
    except Exception:
        _undo(act)
        raise
    report.executed = not dry_run and not report.verification_errors
    if not report.executed:
        _undo(act)
    return report


def _leaves_nothing(notice: ChangeNotice, report: TakeBackReport) -> bool:
    """Whether every rejection the notice names came back with the act: a promoted artifact taken back, or a
    relation owned by one, which is restored with its owner."""
    back = {stable_id(one.artifact_id) for one in report.taken_back}

    def came_back(change: DecidedChange) -> bool:
        if change.key.kind == "relation":
            return parse_connection_id(change.key.artifact_id).src_short in back
        return stable_id(change.key.artifact_id) in back

    return all(rejected_as == "promotion" and came_back(change) for change, rejected_as in notice.rejected)


def _why_not(
    artifact_id: str, status: str, held: Mapping[str, EntityRecord], report: TakeBackReport,
) -> EntityRecord | None:
    """The reference held for a rejected promotion; None, with the reason reported, where nothing is to do."""
    reference = next((record for target, record in held.items() if stable_id(target) == stable_id(artifact_id)), None)
    reason = (
        "the enterprise repository already held it: the rejection was of a change to it, and its reference "
        "still stands for the artifact" if status != "added"
        else "this engagement holds no reference to it: it was taken back already, or not promoted from here"
        if reference is None else None
    )
    if reason is None:
        return reference
    report.skipped.append({"artifact_id": artifact_id, "reason": reason})
    return None


def _errors(act: _Act) -> list[str]:
    return [
        *collect_verification_errors(act.engagement_root, include_diagrams=True),
        *collect_verification_errors(act.enterprise_root, include_diagrams=True),
    ]


def _undo(act: _Act) -> None:
    act.held.restore()
    notify_paths_changed([act.engagement_root, act.enterprise_root])


def _take_back(promotion: RejectedPromotion, act: _Act, report: TakeBackReport) -> None:
    content = text_at(act.enterprise_root, act.tip, promotion.enterprise_path) if promotion.enterprise_path else None
    source = restore_source(promotion, act.engagement_root)
    target = act.engagement_root / source.path
    refusal = (
        "the rejected branch is no longer held here, so there is nothing to restore it from" if content is None
        else f"the engagement already holds a file at {source.path}" if target.exists() else None
    )
    if refusal is not None:
        report.skipped.append({"artifact_id": promotion.artifact_id, "reason": refusal})
        return
    assert content is not None  # noqa: S101 — narrowed by the refusal above
    taken = TakenBack(
        artifact_id=promotion.artifact_id, kind=promotion.change.key.kind, name=promotion.change.name,
        reference_id=promotion.reference.artifact_id, restored_to=source.path, origin=source.origin,
    )
    target.parent.mkdir(parents=True, exist_ok=True)
    write_file(act.held.hold(target), content)
    if taken.kind == "entity":
        _restore_relations(promotion, source, target, act, taken)
        retarget_outgoing_references(taken.reference_id, taken.artifact_id, act.engagement_root)
    remove_file(act.held.hold(promotion.reference.path))
    taken.removed_from_enterprise_checkout = _leave_the_enterprise_checkout(promotion, act)
    report.taken_back.append(taken)


def _restore_relations(
    promotion: RejectedPromotion, source: RestoreSource, entity_file: Path, act: _Act, taken: TakenBack,
) -> None:
    """Give the restored entity its relations back: the branch's, the originals, and the reference's own."""
    relations = act.held.hold(entity_file.with_suffix(OUTGOING_SUFFIX))
    on_branch = text_at(act.enterprise_root, act.tip, relations_path(promotion.enterprise_path))
    if on_branch is not None:
        def lost(declaration: ConnectionDeclaration) -> None:
            _not_restored(taken, declaration.conn_type, declaration.target_id, "its target is not in this engagement")

        named_here = rewrite_outgoing(on_branch, resolve_target=act.in_engagement, on_leaving=lost)
        if parse_outgoing_text(named_here).connections:
            write_file(relations, named_here)

    recorded = promotion.provenance
    if recorded is not None:
        for original in recorded.relations:
            _restore_original(original, relations, act, taken)
    for section in source.relations_in_history:
        _add(relations, section, act, taken)

    of_reference = act.held.hold(promotion.reference.path.with_suffix(OUTGOING_SUFFIX))
    if of_reference.is_file():
        for section in parse_outgoing_file(of_reference).connections:
            _add(relations, section, act, taken)
        remove_file(of_reference)


def _restore_original(original: RelationOriginal, relations: Path, act: _Act, taken: TakenBack) -> None:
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
    _add(relations, dict(original.section), act, taken)


def _add(relations: Path, section: dict[str, object], act: _Act, taken: TakenBack) -> None:
    """Add `section` to the restored entity's relations unless they state it already; a relation whose
    target the engagement no longer holds is named as not restored."""
    conn_type, stated_target = str(section["connection_type"]), str(section["target_entity"])
    target = act.in_engagement(stated_target)
    if target is None:
        _not_restored(taken, conn_type, stated_target, "its target is no longer in this engagement")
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


def _not_restored(taken: TakenBack, conn_type: str, target: str, reason: str) -> None:
    taken.not_restored.append(
        {"connection_id": connection_id(taken.artifact_id, target, conn_type), "reason": reason}
    )


def _leave_the_enterprise_checkout(promotion: RejectedPromotion, act: _Act) -> bool:
    """Remove the artifact from the enterprise checkout where its working branch still holds it: the
    engagement owns it again, and one artifact is not held on both tiers."""
    paths = [promotion.enterprise_path]
    if promotion.change.key.kind == "entity":
        paths.append(relations_path(promotion.enterprise_path))
    still_held = [path for one in paths if (path := act.enterprise_root / one).is_file()]
    for path in still_held:
        remove_file(act.held.hold(path))
    return bool(still_held)
