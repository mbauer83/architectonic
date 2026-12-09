"""Rejecting what is left open on a review, with a reason the proposing engagement is shown.

A rejection is always of everything still open — the whole set, or what an acceptance left — so it is consistent
by construction: nothing open is left to depend on what it rejects. Changes `main` moved under are part of the
remainder, because rejecting is the one decision open to them. The request names the remainder it saw, with
each change's digest, and is refused where that is not what is open now: a proposer who pushed meanwhile has
their new changes kept open, not rejected unseen.

Nothing reaches `main`; the decision is recorded on `arch/review-decisions`, and the branch, with nothing left
open on it, is deleted.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from src.application.access.acting import acting_attribution
from src.application.modeling.review_refusal import ReviewConcern, ReviewRefused
from src.application.modeling.review_units import ChangeKey, DecisionRecord, ReviewUnit, decided_change
from src.infrastructure.enterprise_review import accept_intents
from src.infrastructure.enterprise_review.decision_records import decided_now, new_decision_id, record_decision
from src.infrastructure.enterprise_review.review_accept import ChosenChange, fetch
from src.infrastructure.enterprise_review.review_closing import close_if_decided
from src.infrastructure.enterprise_review.review_locks import review_lock
from src.infrastructure.enterprise_review.reviews import read_review


@dataclass(frozen=True, slots=True)
class RejectOutcome:
    """What a rejection decided: the changes, the decision recording it, and whether the review is closed."""

    review_id: str
    rejected: tuple[ReviewUnit, ...]
    decision_id: str
    closed: bool


def reject_changes(
    enterprise_root: Path, review_id: str, remainder: Iterable[ChosenChange], *, reason: str,
    now: datetime | None = None,
) -> RejectOutcome:
    """Reject everything open on the review, as the caller saw it, for `reason`."""
    said = reason.strip()
    if not said:
        raise ReviewRefused("reason_required", "A rejection needs a reason; the proposing engagement is shown it.")
    seen = {one.key: one.digest for one in remainder}
    with review_lock(review_id):
        fetch(enterprise_root)
        accept_intents.resolve(enterprise_root)
        review = read_review(enterprise_root, review_id)
        units = review.graph.units
        open_now = {key: units[key].digest for key in review.graph.open_keys()}
        _refuse_another_remainder(seen, open_now)
        if not open_now:
            raise ReviewRefused("not_open", "Nothing on this review is open; there is nothing to reject.")
        moment, stamp = decided_now(now)
        attribution = acting_attribution()
        record = DecisionRecord(
            decision_id=new_decision_id(moment), review_id=review_id, tip=review.tip,
            engagement=review.origin.engagement, verdict="reject",
            decided_by=attribution.account if attribution else "the local user", decided_at=stamp,
            changes=tuple(decided_change(units[key]) for key in sorted(open_now)),
            reason=said,
        )
        record_decision(enterprise_root, record)
        closed = close_if_decided(enterprise_root, review_id)
        return RejectOutcome(review_id, tuple(units[key] for key in sorted(open_now)), record.decision_id, closed)


def _refuse_another_remainder(seen: Mapping[ChangeKey, str], open_now: Mapping[ChangeKey, str]) -> None:
    moved = [ReviewConcern(key, "changed since the review was read") for key in seen
             if key in open_now and open_now[key] != seen[key]]
    if moved:
        raise ReviewRefused("review_moved", "The branch changed since the review was read; read it again.",
                            tuple(moved))
    if seen.keys() != open_now.keys():
        concerns = (
            *(ReviewConcern(key, "open, and not named") for key in sorted(open_now.keys() - seen.keys())),
            *(ReviewConcern(key, "named, and not open") for key in sorted(seen.keys() - open_now.keys())),
        )
        raise ReviewRefused(
            "remainder_mismatch", "A rejection covers exactly what is open; the changes named are not that.",
            concerns,
        )
