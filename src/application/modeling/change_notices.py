"""What an engagement is told of the rejections of its work: one notice per rejection, until dismissed or expired.

A notice is read from the decision records each time it is asked for, never copied: the record on the enterprise
remote is the fact, and a notice is how long this engagement is shown it. It names the reviewer, the reason and
the changes — those this engagement recorded as changes, and the promotions it made — and goes when the
engagement dismisses it (for the engagement, not per person: the notice is about the engagement's work) or when
`reviews.rejection_notice_days` have passed. The changes keep the reason in their own records after it goes.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal

from src.application.modeling.review_read import key_row
from src.application.modeling.review_units import DecidedChange, DecisionRecord

#: How this engagement put a rejected artifact forward: as a recorded change, or by promoting it.
RejectedAs = Literal["change", "promotion"]


@dataclass(frozen=True, slots=True)
class ChangeNotice:
    """One rejection of this engagement's work, as it is shown until dismissed or expired."""

    decision: DecisionRecord
    rejected: tuple[tuple[DecidedChange, RejectedAs], ...]
    expires_at: datetime

    @property
    def notice_id(self) -> str:
        return self.decision.decision_id


def notices(
    decisions: Iterable[DecisionRecord], *, is_ours: Callable[[DecisionRecord], bool], dismissed: frozenset[str],
    now: datetime, days: int, recorded_as_change: Callable[[str], bool],
) -> tuple[ChangeNotice, ...]:
    """The rejections of this engagement's work still shown: not dismissed, not expired; in the order decided."""
    shown = (
        ChangeNotice(
            decision,
            tuple((change, "change" if recorded_as_change(change.key.artifact_id) else "promotion")
                  for change in decision.changes),
            _decided_at(decision) + timedelta(days=days),
        )
        for decision in decisions
        if decision.verdict == "reject" and is_ours(decision) and decision.decision_id not in dismissed
    )
    return tuple(sorted((one for one in shown if one.expires_at > now), key=notice_position))


def _decided_at(decision: DecisionRecord) -> datetime:
    return datetime.fromisoformat(decision.decided_at.replace("Z", "+00:00"))


def notice_row(notice: ChangeNotice) -> dict[str, object]:
    """A notice as both surfaces answer it."""
    decision = notice.decision
    return {
        "notice_id": notice.notice_id, "review_id": decision.review_id, "decided_by": decision.decided_by,
        "decided_at": decision.decided_at, "reason": decision.reason,
        "expires_at": notice.expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "changes": [{**key_row(change.key), "name": change.name, "rejected_as": rejected_as}
                    for change, rejected_as in notice.rejected],
    }


def notice_position(notice: ChangeNotice) -> tuple[str, str]:
    """In the order the rejections were decided, as `notices` answers them."""
    return (notice.decision.decided_at, notice.notice_id)
