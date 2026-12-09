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


def accept_changes(
    enterprise_root: Path, review_id: str, chosen: Iterable[ChosenChange], *,
    include_needed: bool, note: str, dry_run: bool, now: datetime | None = None,
) -> AcceptOutcome:
    """Accept `chosen` (and with `include_needed`, what they need) from the review into `main`."""
    choice = tuple(chosen)
    with review_lock(review_id):
        fetch(enterprise_root)
        accept_intents.resolve(enterprise_root)
        for attempt in range(2):
            if attempt:
                fetch(enterprise_root)
            review = read_review(enterprise_root, review_id)
            selection = _selection(review, choice, include_needed=include_needed)
            moment, stamp = decided_now(now)
            record = _record(review, selection, decision_id=new_decision_id(moment), decided_at=stamp)
            message = _message(review, selection, record, note)
            with build_accept_tree(enterprise_root, review, selection, message) as tree:
                if dry_run:
                    return _outcome(review, choice, selection, commit=None, decision=None, dry_run=True)
                if _pushed(enterprise_root, tree, record):
                    break
            if attempt == 1:
                raise ReviewRefused("main_moved", "main moved twice while accepting; nothing was accepted.")
        committed = replace(record, commit=tree.commit)
        record_decision(enterprise_root, committed)
        accept_intents.forget(enterprise_root, committed.decision_id)
        closed = _close_if_decided(enterprise_root, review_id)
        return _outcome(review, choice, selection, commit=tree.commit, decision=committed.decision_id,
                        dry_run=False, closed=closed)


def fetch(enterprise_root: Path) -> None:
    """Bring `main`, the review branches and the decisions up to the remote, so a decision is made on what is
    there now."""
    ask_origin(enterprise_root, "fetch", "-q", "--prune", "origin")


def _selection(
    review: ReviewRead, choice: tuple[ChosenChange, ...], *, include_needed: bool,
) -> frozenset[ChangeKey]:
    units = review.graph.units
    moved = [
        ReviewConcern(one.key, f"now stands {units[one.key].standing} with another digest" if one.key in units
                      else "no longer on the branch")
        for one in choice if one.key not in units or units[one.key].digest != one.digest
    ]
    if moved:
        raise ReviewRefused(
            "review_moved", "The branch changed since the review was read; read it again.", tuple(moved),
        )
    keys = frozenset(one.key for one in choice)
    selection = review.graph.closure(keys) if include_needed else keys
    refusal = review.graph.refusal(selection)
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
) -> AcceptOutcome:
    chosen = {one.key for one in choice}
    units = review.graph.units
    return AcceptOutcome(
        review_id=review.review_id, accepted=tuple((units[key], key not in chosen) for key in sorted(selection)),
        main=review.main, commit=commit, decision_id=decision, dry_run=dry_run, closed=closed,
    )
