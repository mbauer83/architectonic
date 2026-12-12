"""A decision on a review as both surfaces answer it, and its refusals."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from typing import Any

from src.application.modeling.review_refusal import ReviewRefused, concern_row
from src.application.modeling.review_units import ChangeKey, ReviewUnit, change_kind
from src.infrastructure.enterprise_review.review_accept import AcceptOutcome, ChosenChange
from src.infrastructure.enterprise_review.review_reject import RejectOutcome


def chosen_changes(rows: Iterable[Mapping[str, Any]]) -> tuple[ChosenChange, ...]:
    """The changes a request names, as `kind`, `artifact_id` and `digest` objects."""
    return tuple(
        ChosenChange(ChangeKey(kind, str(row["artifact_id"])), str(row["digest"]))
        for row in rows if (kind := change_kind(str(row["kind"]))) is not None
    )


def _decided(unit: ReviewUnit, *, included: bool) -> dict[str, object]:
    return {
        "kind": unit.key.kind, "artifact_id": unit.key.artifact_id, "name": unit.name, "status": unit.status,
        "included": included,
    }


def accept_row(outcome: AcceptOutcome) -> dict[str, object]:
    return {
        "review_id": outcome.review_id, "dry_run": outcome.dry_run, "main": outcome.main,
        "commit": outcome.commit, "decision_id": outcome.decision_id, "closed": outcome.closed,
        "accepted": [_decided(unit, included=included) for unit, included in outcome.accepted],
        "dropped": [_decided(unit, included=False) for unit in outcome.dropped],
        "dropped_decision_id": outcome.dropped_decision_id,
    }


def reject_row(outcome: RejectOutcome) -> dict[str, object]:
    return {
        "review_id": outcome.review_id, "decision_id": outcome.decision_id, "closed": outcome.closed,
        "rejected": [_decided(unit, included=False) for unit in outcome.rejected],
    }


def refusal_details(refused: ReviewRefused) -> dict[str, list[dict[str, str | None]]]:
    return {"concerns": [concern_row(concern) for concern in refused.concerns]}
