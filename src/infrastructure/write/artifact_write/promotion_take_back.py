"""Taking promotions that will not reach `main` back into the engagement that made them.

A promotion replaced each artifact with a reference to its enterprise copy. Once a reviewer has rejected the
copy, or the working branch holding it is withdrawn, it will not reach `main`, and the reference stands for
nothing. Taking back is the inverse of the promotion, for every promotion the subject names — a rejection's
notice, or a withdrawn branch (`TakeBackSubject`) — in one act:

* the artifact is restored from the tip of the rejected branch to the place it lay (`_take_back_sources`);
* its relations are those the branch holds, named as the engagement names their targets, and the originals
  of the relations that did not go along — the relation re-homed with an engagement entity comes home, the
  association a relation was downgraded to is removed for the relation itself, a relation left behind
  returns;
* every relation that names the reference names the artifact again (`retarget_outgoing_references`, the one
  reader of a relation's target);
* the reference is removed, and the artifact leaves the enterprise checkout where that still holds it. Where the
  rejection closed the review the checkout was submitted from, the checkout first leaves that branch for `main`,
  through the lifecycle the background poll leaves it by (`leave_a_review_the_rejection_closed`): a submitted
  branch is no one's to edit, and an edit there left it dirty — "manual recovery" — until the poll came.

A promotion of an entity the enterprise already held one like is taken back from the engagement's own history
instead (`_take_back_matched`). Which promotions a notice's take-back concerns is `rejected_promotions`'s.

Both trees are verified whole afterwards. A finding the act introduced undoes all of it; so does a dry run,
which answers what the act would do, verified. A relation that cannot be restored — its target is gone — is
named in the answer and does not refuse the act. The answer also says whether the act leaves nothing on the
notice (`notice_dismissed`), which is for whoever shows the notice to act on (`change_notice_store`).
"""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.change_notices import ChangeNotice, RejectedAs, TakeBackSubject
from src.application.modeling.enterprise_reference import GLOBAL_ARTIFACT_REFERENCE_TYPE, references_by_target
from src.application.modeling.review_units import DecidedChange
from src.application.verification.artifact_verifier import ArtifactRegistry
from src.domain.artifact_id import connection_id, stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.repository.connection_declaration import ConnectionDeclaration
from src.infrastructure.artifact_index import notify_paths_changed, shared_artifact_index
from src.infrastructure.git.enterprise_branch_lifecycle import (
    a_rejection_closed_the_review,
    leave_a_review_the_rejection_closed,
)
from src.infrastructure.git.git_history_reads import text_at
from src.infrastructure.write.artifact_write._promote_file_ops import retarget_outgoing_references, rewrite_outgoing
from src.infrastructure.write.artifact_write._take_back_matched import take_back_matched
from src.infrastructure.write.artifact_write._take_back_relations import (
    Act,
    Held,
    TakenBack,
    add_relation,
    not_restored,
    restore_original,
    take_over_the_relations_of,
)
from src.infrastructure.write.artifact_write._take_back_sources import (
    RejectedPromotion,
    RejectedPromotions,
    RestoreSource,
    rejected_promotions,
    relations_path,
    restore_source,
    subject_of,
)
from src.infrastructure.write.artifact_write.parse_existing import parse_outgoing_text
from src.infrastructure.write.artifact_write.relation_ownership import OUTGOING_SUFFIX
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file
from src.infrastructure.write.artifact_write.verify import collect_verification_errors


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


@dataclass(frozen=True, slots=True)
class AwaitingTakeBack:
    """What a reference that stands for a rejected promotion not yet taken back is kept for: the notice whose
    take-back restores the artifact, whether that notice is still shown, and where the artifact is restored
    from — said in full, because a notice no longer shown is not there to say it."""

    notice_id: str
    notice_shown: bool
    restore_from: str

    @classmethod
    def of(cls, notice: ChangeNotice, *, shown: bool) -> AwaitingTakeBack:
        decision = notice.decision
        return cls(notice.notice_id, shown, (
            f"the rejected branch of review {decision.review_id} at {decision.tip[:12]}, by taking back notice "
            f"{notice.notice_id}"
        ))


def as_put_forward(
    repo: ArtifactRepository, changes: tuple[DecidedChange, ...],
) -> tuple[tuple[DecidedChange, RejectedAs], ...]:
    """`changes` each as this engagement put it forward: a promotion where it holds a reference to the artifact
    the change is of, a change otherwise — for a branch no decision has named its changes on."""
    engagement_root = next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)
    referenced = (
        frozenset(stable_id(target) for target in _held_references(engagement_root)) if engagement_root
        else frozenset()
    )
    return tuple((change, "promotion" if subject_of(change) in referenced else "change") for change in changes)


def references_awaiting_take_back(repo: ArtifactRepository, notice: TakeBackSubject) -> tuple[str, ...]:
    """The references `notice`'s take-back would remove: each stands for work that can still come back."""
    return tuple(one.artifact_id for one in rejected_promotions_of(repo, notice).references)


def rejected_promotions_of(repo: ArtifactRepository, notice: TakeBackSubject) -> RejectedPromotions:
    """What `notice`'s take-back concerns, given the references the engagement of `repo` holds now."""
    engagement_root = next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)
    if engagement_root is None:
        return RejectedPromotions((), (), ())
    return rejected_promotions(notice, _held_references(engagement_root))


def _held_references(engagement_root: Path) -> dict[str, EntityRecord]:
    """Every reference the engagement holds now, by the enterprise artifact it stands for, as its index holds
    them: every write tells the index of the files it changed, and a sync of the checkout refreshes it."""
    repo = ArtifactRepository(shared_artifact_index(engagement_root), scope=UNRESTRICTED)
    return references_by_target(repo.list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE))


def take_back_promotions(
    repo: ArtifactRepository, notice: TakeBackSubject, *, dry_run: bool = True,
) -> TakeBackReport:
    """Take every promotion `notice` names that will not reach `main` back into the engagement, or say what
    that would do. `notice` is a rejection, or a working branch withdrawn before any review."""
    report = TakeBackReport(notice_id=notice.subject_id, dry_run=dry_run)
    engagement_root = next((mount.root for mount in repo.repo_mounts if mount.scope == "engagement"), None)
    enterprise_root = repo.enterprise_root
    if engagement_root is None or enterprise_root is None:
        raise ValueError("Taking a promotion back needs an engagement and an enterprise repository.")

    # A rejection that closed the review leaves the checkout on a branch no one edits any more: it leaves for
    # `main` as the poll would, before the act, so nothing is removed from the rejected branch to leave it dirty.
    # A dry run answers as if it had (`act.leaving_the_branch`), and leaves it where it is.
    leaving_the_branch = a_rejection_closed_the_review(enterprise_root)
    if leaving_the_branch and not dry_run:
        leave_a_review_the_rejection_closed(enterprise_root)
        leaving_the_branch = False

    # The act reads the engagement as it stands on disk, as every whole-tree act does, a file written beside the
    # product included; the reads that list and offer take-backs read the index as it is kept.
    shared_artifact_index(engagement_root).refresh()
    held_references = _held_references(engagement_root)
    promotions = rejected_promotions(notice, held_references)
    report.skipped.extend(promotions.skipped)
    if not promotions.references:
        return report

    going = {one.artifact_id for one in promotions.references}
    act = Act(
        engagement_root=engagement_root, enterprise_root=enterprise_root, tip=notice.tip,
        file_of=ArtifactRegistry(shared_artifact_index(engagement_root)).find_file_by_id,
        reference_of={
            stable_id(target): record.artifact_id for target, record in held_references.items()
            if record.artifact_id not in going
        },
        taken_back_ids=frozenset(
            stable_id(one.artifact_id) for one in (*promotions.added, *promotions.matched)
        ),
        held=Held(engagement_root),
        leaving_the_branch=leaving_the_branch,
    )
    try:
        for promotion in promotions.added:
            _take_back(promotion, act, report)
        for matched in promotions.matched:
            taken = take_back_matched(matched, act)
            if isinstance(taken, TakenBack):
                report.taken_back.append(taken)
            else:
                report.skipped.append({"artifact_id": matched.artifact_id, "reason": taken})
        notify_paths_changed(act.held.altered())
        report.verification_errors = _introduced(act)
        report.notice_dismissed = not report.verification_errors and all(
            rejected_as == "promotion" and subject_of(change) in act.answered
            for change, rejected_as in notice.rejected
        )
    except Exception:
        _undo(act)
        raise
    report.executed = not dry_run and not report.verification_errors
    if not report.executed:
        _undo(act)
    return report


def _introduced(act: Act) -> list[str]:
    """The findings the act introduced, both trees verified whole. Where they verify after it, it introduced
    none, and nothing is asked of the trees before it: what was there before is read only where something is
    found, by putting the files the act changed back for the moment it takes, and the act again after."""
    after = _errors(act)
    if not after:
        return []
    done = act.held.current()
    notify_paths_changed(act.held.restore())
    try:
        before = _errors(act)
    finally:
        notify_paths_changed(act.held.put(done))
    return [error for error in after if error not in before]


def _errors(act: Act) -> list[str]:
    return [
        *collect_verification_errors(act.engagement_root, include_diagrams=True, within_the_repository=True),
        *collect_verification_errors(act.enterprise_root, include_diagrams=True, within_the_repository=True),
    ]


def _undo(act: Act) -> None:
    notify_paths_changed(act.held.restore())


def _take_back(promotion: RejectedPromotion, act: Act, report: TakeBackReport) -> None:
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
    act.answered.add(stable_id(promotion.artifact_id))
    report.taken_back.append(taken)


def _restore_relations(
    promotion: RejectedPromotion, source: RestoreSource, entity_file: Path, act: Act, taken: TakenBack,
) -> None:
    """Give the restored entity its relations back: the branch's, the originals, and the reference's own."""
    relations = act.held.hold(entity_file.with_suffix(OUTGOING_SUFFIX))
    on_branch = text_at(act.enterprise_root, act.tip, relations_path(promotion.enterprise_path))
    if on_branch is not None:
        def lost(declaration: ConnectionDeclaration) -> None:
            not_restored(taken, declaration.conn_type, declaration.target_id, "its target is not in this engagement")

        named_here = rewrite_outgoing(on_branch, resolve_target=act.in_engagement, on_leaving=lost)
        went_along = parse_outgoing_text(named_here).connections
        if went_along:
            write_file(relations, named_here)
        # The relations that went along come back as the branch states them: each is restored, and named so.
        taken.relations_restored.extend(
            connection_id(taken.artifact_id, str(one["target_entity"]), str(one["connection_type"]))
            for one in went_along
        )

    recorded = promotion.provenance
    if recorded is not None:
        for original in recorded.relations:
            restore_original(original, relations, act, taken)
    for section in source.relations_in_history:
        add_relation(relations, section, act, taken)
    take_over_the_relations_of(promotion.reference, relations, act, taken)


def _leave_the_enterprise_checkout(promotion: RejectedPromotion, act: Act) -> bool:
    """Remove the artifact from the enterprise checkout where its working branch still holds it: the
    engagement owns it again, and one artifact is not held on both tiers. Nothing where the checkout is leaving
    the branch for `main`, which never held it."""
    if act.leaving_the_branch:
        return False
    paths = [promotion.enterprise_path]
    if promotion.change.key.kind == "entity":
        paths.append(relations_path(promotion.enterprise_path))
    still_held = [path for one in paths if (path := act.enterprise_root / one).is_file()]
    for path in still_held:
        remove_file(act.held.hold(path))
    return bool(still_held)
