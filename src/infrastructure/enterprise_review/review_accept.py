"""Accepting a consistent subset of a review: one new commit on the enterprise `main`, then its decision.

**A synthetic commit, built in a worktree at `main` as last fetched.** Merging the branch takes everything and
cherry-picking takes whole promotion runs, so neither accepts a subset. Whole-file changes take the tip's
blob, bytes and all, so ids, timestamps and formatting stay exactly as proposed; a relation, which shares its
file with relations the reviewer may have left open, is carried section by section (`relation_carry`). The
worktree is named as the enterprise repository, so it is verified as one, by the same whole-tree check every
enterprise save runs. A refusal leaves nothing committed.

**Push, then record, as a saga.** The intent is persisted before `main` is pushed (`accept_intents`); the push
is never forced, and refused once because `main` moved it is rebuilt on the new `main` and verified again;
refused twice, nothing was accepted. A decision is recorded only for a commit that landed, and an intent left
by a crash between the two is resolved before the next decision on the deployment.

**A relation dropped explicitly** — owned by an entity accepted here, and left off `main` by the reviewer's
choice (`ReviewGraph.left_out_relations`) — is rejected in the same act: a rejection decision is recorded for it
once the accept has landed, so the proposing engagement's notice names it, and the answer does too.

The deployment's own enterprise checkout is not touched: its next sync fast-forwards `main`.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path

from src.application.access.acting import acting_attribution
from src.application.modeling.review_read import ReviewRead
from src.application.modeling.review_refusal import ReviewConcern, ReviewRefused, refused_selection
from src.application.modeling.review_units import ChangeKey, DecisionRecord, ReviewUnit, decided_change
from src.infrastructure.enterprise_review import accept_intents
from src.infrastructure.enterprise_review.accept_tree import AcceptTree, build_accept_tree
from src.infrastructure.enterprise_review.decision_records import decided_now, new_decision_id, record_decision
from src.infrastructure.enterprise_review.review_locks import review_lock
from src.infrastructure.enterprise_review.reviews import read_review
from src.infrastructure.git._git_command import ask_origin
from src.infrastructure.git.commit_trailers import DECISION_TRAILER, ENGAGEMENT_TRAILER, REVIEWED_FROM_TRAILER, trailer


@dataclass(frozen=True, slots=True)
class ChosenChange:
    """A change the reviewer chose, as it was when they chose it."""

    key: ChangeKey
    digest: str


@dataclass(frozen=True, slots=True)
class AcceptOutcome:
    """What an accept did, or with `dry_run` would do: the changes, which were included for others, the commit
    on `main` and the decision that records it."""

    review_id: str
    accepted: tuple[tuple[ReviewUnit, bool], ...]
    main: str
    commit: str | None
    decision_id: str | None
    dry_run: bool
    #: Whether nothing is left open on the review: its branch is deleted.
    closed: bool
    #: The relations dropped explicitly: rejected in the same act, off `main`.
    dropped: tuple[ReviewUnit, ...] = ()
    #: The decision recording the dropped relations' rejection; None for a dry run or where none was dropped.
    dropped_decision_id: str | None = None


def accept_changes(
    enterprise_root: Path, review_id: str, chosen: Iterable[ChosenChange], *,
    include_needed: bool, note: str, dry_run: bool, now: datetime | None = None,
    drop: Iterable[ChosenChange] = (),
) -> AcceptOutcome:
    """Accept `chosen` (and with `include_needed`, what they need and the relations they own) from the review
    into `main`, rejecting the relations in `drop` — owned by an entity accepted here — in the same act."""
    choice, dropping = tuple(chosen), tuple(drop)
    with review_lock(review_id):
        fetch(enterprise_root)
        accept_intents.resolve(enterprise_root)
        for attempt in range(2):
            if attempt:
                fetch(enterprise_root)
            review = read_review(enterprise_root, review_id)
            selection = _selection(review, choice, dropping, include_needed=include_needed)
            moment, stamp = decided_now(now)
            record = _record(review, selection, decision_id=new_decision_id(moment), decided_at=stamp)
            message = _message(review, selection, record, note)
            with build_accept_tree(enterprise_root, review, selection, message) as tree:
                if dry_run:
                    return _outcome(review, choice, selection, commit=None, decision=None, dry_run=True,
                                    dropped=dropping)
                if _pushed(enterprise_root, tree, record):
                    break
            if attempt == 1:
                raise ReviewRefused("main_moved", "main moved twice while accepting; nothing was accepted.")
        committed = replace(record, commit=tree.commit)
        record_decision(enterprise_root, committed)
        accept_intents.forget(enterprise_root, committed.decision_id)
        dropped_decision = _record_dropped(enterprise_root, review, committed, dropping, note=note, now=now)
        closed = _close_if_decided(enterprise_root, review_id)
        return replace(
            _outcome(review, choice, selection, commit=tree.commit, decision=committed.decision_id,
                     dry_run=False, closed=closed, dropped=dropping),
            dropped_decision_id=dropped_decision,
        )


def fetch(enterprise_root: Path) -> None:
    """Bring `main`, the review branches and the decisions up to the remote, so a decision is made on what is
    there now."""
    ask_origin(enterprise_root, "fetch", "-q", "--prune", "origin")


def _selection(
    review: ReviewRead, choice: tuple[ChosenChange, ...], dropping: tuple[ChosenChange, ...], *,
    include_needed: bool,
) -> frozenset[ChangeKey]:
    units = review.graph.units
    moved = [
        ReviewConcern(one.key, f"now stands {units[one.key].standing} with another digest" if one.key in units
                      else "no longer on the branch")
        for one in (*choice, *dropping) if one.key not in units or units[one.key].digest != one.digest
    ]
    if moved:
        raise ReviewRefused(
            "review_moved", "The branch changed since the review was read; read it again.", tuple(moved),
        )
    keys, dropped = frozenset(one.key for one in choice), frozenset(one.key for one in dropping)
    selection = review.graph.with_owned_relations(keys, dropped) if include_needed else keys
    refusal = review.graph.refusal(selection, dropped)
    if refusal is not None:
        raise refused_selection(refusal)
    return selection


def _record(
    review: ReviewRead, selection: frozenset[ChangeKey], *, decision_id: str, decided_at: str,
) -> DecisionRecord:
    attribution = acting_attribution()
    units = review.graph.units
    return DecisionRecord(
        decision_id=decision_id, review_id=review.review_id, tip=review.tip, engagement=review.origin.engagement,
        verdict="accept", decided_by=attribution.account if attribution else "the local user",
        decided_at=decided_at,
        changes=tuple(decided_change(units[key]) for key in sorted(selection)),
    )


def _record_dropped(
    enterprise_root: Path, review: ReviewRead, accepted: DecisionRecord, dropping: tuple[ChosenChange, ...], *,
    note: str, now: datetime | None,
) -> str | None:
    """Reject the relations dropped explicitly, as a decision of their own after the accept landed: the
    proposing engagement is told of them as of any rejection."""
    if not dropping:
        return None
    units = review.graph.units
    moment, stamp = decided_now(now)
    owners = sorted({units[key].name for key in _owners(review, dropping)})
    reason = (
        f"Dropped when {', '.join(owners)} was accepted (decision {accepted.decision_id}): the reviewer took the "
        "entity into the enterprise repository without this relation."
        + (f" {note.strip()}" if note.strip() else "")
    )
    record = replace(
        accepted, decision_id=new_decision_id(moment), verdict="reject", decided_at=stamp, commit="",
        changes=tuple(decided_change(units[one.key]) for one in sorted(dropping, key=lambda one: one.key)),
        reason=reason,
    )
    record_decision(enterprise_root, record)
    return record.decision_id


def _owners(review: ReviewRead, dropping: tuple[ChosenChange, ...]) -> frozenset[ChangeKey]:
    graph = review.graph
    return frozenset(
        owner for owner in graph.units for one in dropping if one.key in graph.owned_relations(owner)
    )


def _message(review: ReviewRead, selection: frozenset[ChangeKey], record: DecisionRecord, note: str) -> str:
    proposer = review.origin.engagement or review.branch
    head = f"Accept {len(selection)} of {len(review.units)} changes proposed by {proposer}"
    trailers = [
        *([trailer(ENGAGEMENT_TRAILER, review.origin.engagement)] if review.origin.engagement else []),
        trailer(REVIEWED_FROM_TRAILER, f"{review.branch} at {review.tip[:7]}"),
        trailer(DECISION_TRAILER, record.decision_id),
    ]
    return "\n\n".join(part for part in (head, note.strip(), "\n".join(trailers)) if part)


def _pushed(enterprise_root: Path, tree: AcceptTree, record: DecisionRecord) -> bool:
    accept_intents.remember(enterprise_root, replace(record, commit=tree.commit))
    if tree.push_to_main():
        return True
    accept_intents.forget(enterprise_root, record.decision_id)
    return False


def _close_if_decided(enterprise_root: Path, review_id: str) -> bool:
    from src.infrastructure.enterprise_review.review_closing import close_if_decided  # noqa: PLC0415

    return close_if_decided(enterprise_root, review_id)


def _outcome(
    review: ReviewRead, choice: tuple[ChosenChange, ...], selection: frozenset[ChangeKey], *,
    commit: str | None, decision: str | None, dry_run: bool, closed: bool = False,
    dropped: tuple[ChosenChange, ...] = (),
) -> AcceptOutcome:
    chosen = {one.key for one in choice}
    units = review.graph.units
    return AcceptOutcome(
        review_id=review.review_id, accepted=tuple((units[key], key not in chosen) for key in sorted(selection)),
        main=review.main, commit=commit, decision_id=decision, dry_run=dry_run, closed=closed,
        dropped=tuple(units[key] for key in sorted(one.key for one in dropped)),
    )
