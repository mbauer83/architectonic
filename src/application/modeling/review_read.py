"""A review as a reviewer reads it: who proposed it, each change with its standing and needs, and the decisions.

One read for both surfaces and both shapes: the list of reviews counts each review's changes by standing, and a
review's own read answers every change with what it needs, what needs it, what it moves together with and why
it cannot be accepted where it cannot. The dependency answers are `review_graph`'s, so the page that selects
on them and the accept that repeats the closure agree.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass
from functools import cached_property

from src.application.modeling.review_graph import ReviewGraph
from src.application.modeling.review_units import ChangeKey, DecidedChange, DecisionRecord, ReviewUnit, Standing


@dataclass(frozen=True, slots=True)
class ReviewOrigin:
    """Who proposed a review and from where, as the branch's commits say: their `Engagement` and
    `Requested-by` trailers, and when its tip was committed. Empty where no commit says."""

    engagement: str = ""
    submitted_by: str = ""
    submitted_at: str = ""


@dataclass(frozen=True)
class ReviewRead:
    """One review branch read on three sides."""

    review_id: str
    branch: str
    tip: str
    main: str
    base: str
    origin: ReviewOrigin
    units: tuple[ReviewUnit, ...]
    decisions: tuple[DecisionRecord, ...] = ()

    @cached_property
    def graph(self) -> ReviewGraph:
        return ReviewGraph(self.units)

    def has_open(self) -> bool:
        """Whether anything on the branch is left to decide: what keeps a review in the list."""
        return bool(self.graph.open_keys())


def decided_units(decisions: tuple[DecisionRecord, ...]) -> tuple[ReviewUnit, ...]:
    """The changes of a review whose branch is gone, as its decisions name them: each at its latest decision.

    The branch held the two sides the fields and the needs were read from, so a change read from its record
    says neither: what it was, what the branch did to it, and how it was decided."""
    latest = {
        change.key: _decided_unit(change, record)
        for record in sorted(decisions, key=lambda record: (record.decided_at, record.decision_id))
        for change in record.changes
    }
    return tuple(sorted(latest.values(), key=lambda unit: (unit.name.lower(), unit.key)))


def _decided_unit(change: DecidedChange, record: DecisionRecord) -> ReviewUnit:
    return ReviewUnit(
        key=change.key, name=change.name, status=change.status,
        standing="accepted" if record.verdict == "accept" else "rejected", digest=change.digest, fields=(),
        needs=frozenset(), paths=change.paths,
    )


def review_position(review: ReviewRead) -> tuple[str, str]:
    """Where a review sits in the order both surfaces list them: oldest submission first, the queue's front."""
    return (review.origin.submitted_at, review.review_id)


def key_row(key: ChangeKey) -> dict[str, str]:
    return {"kind": key.kind, "artifact_id": key.artifact_id}


def _counts(review: ReviewRead) -> dict[str, int]:
    counted = Counter(unit.standing for unit in review.units)
    standings: tuple[Standing, ...] = ("open", "moved_upstream", "accepted", "rejected", "upstream")
    return {standing: counted[standing] for standing in standings}


def review_summary_row(review: ReviewRead) -> dict[str, object]:
    """A review as the list shows it: who proposed it, and how many of its changes stand where."""
    return {
        "review_id": review.review_id, "branch": review.branch, "tip": review.tip,
        "engagement": review.origin.engagement, "submitted_by": review.origin.submitted_by,
        "submitted_at": review.origin.submitted_at,
        "counts": _counts(review),
        "kinds": dict(sorted(Counter(unit.key.kind for unit in review.units).items())),
    }


def _change_row(unit: ReviewUnit) -> dict[str, object]:
    return {
        **key_row(unit.key), "name": unit.name, "status": unit.status, "standing": unit.standing,
        "digest": unit.digest,
        "fields": [{"field": f.field, "before": f.before, "after": f.after} for f in unit.fields],
    }


def review_list_row(review: ReviewRead) -> dict[str, object]:
    """A review as the list shows it, with each change and its standing."""
    return {**review_summary_row(review), "changes": [_change_row(unit) for unit in review.units]}


def _unit_row(review: ReviewRead, unit: ReviewUnit) -> dict[str, object]:
    graph = review.graph
    return {
        **_change_row(unit),
        "needs": [key_row(key) for key in sorted(graph.needs(unit.key))],
        "needed_by": [key_row(key) for key in sorted(graph.needed_by(unit.key))],
        "moves_with": [key_row(key) for key in sorted(graph.moves_with(unit.key))],
        "blocked_by": graph.blocked_by(unit.key),
    }


def decision_row(record: DecisionRecord) -> dict[str, object]:
    return {
        "decision_id": record.decision_id, "verdict": record.verdict, "decided_by": record.decided_by,
        "decided_at": record.decided_at, "reason": record.reason or None, "commit": record.commit or None,
        "changes": [{**key_row(change.key), "name": change.name, "digest": change.digest} for change in record.changes],
    }


def review_detail_row(review: ReviewRead) -> dict[str, object]:
    """A review as its own page reads it: every change with its needs, and every decision made on it."""
    return {
        **review_summary_row(review), "main": review.main, "base": review.base,
        "changes": [_unit_row(review, unit) for unit in review.units],
        "decisions": [decision_row(record) for record in review.decisions],
    }
