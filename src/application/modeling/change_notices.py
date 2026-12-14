"""What an engagement is told of the rejections of its work: one notice per rejection, until dismissed or expired.

A notice is read from the decision records each time it is asked for, never copied: the record on the enterprise
remote is the fact, and a notice is how long this engagement is shown it. It names the reviewer, the reason and
the changes — those this engagement recorded as changes, and the promotions it made — and goes when the
engagement dismisses it (for the engagement, not per person: the notice is about the engagement's work) or when
`reviews.rejection_notice_days` have passed. The changes keep the reason in their own records after it goes, and
a promotion it names can be taken back for as long as the decision record is held (`rejections`): showing a
notice is display, and what the rejection leaves to do does not end with it.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Literal, Protocol

from src.application.modeling.review_read import key_row
from src.application.modeling.review_units import DecidedChange, DecisionRecord

#: How this engagement put a rejected artifact forward: as a recorded change, or by promoting it.
RejectedAs = Literal["change", "promotion"]


class TakeBackSubject(Protocol):
    """What taking promotions back acts on: a branch tip the promoted artifacts are restored from, and the
    changes on it that are not going to `main`, each with how this engagement put it forward. A rejection is
    one (`ChangeNotice`); a working branch withdrawn before any review is the other."""

    @property
    def subject_id(self) -> str: ...

    @property
    def tip(self) -> str: ...

    @property
    def rejected(self) -> tuple[tuple[DecidedChange, RejectedAs], ...]: ...

    @property
    def rejected_at(self) -> datetime | None:
        """When its promotions stopped being on their way to `main`: a reference written later is of a later
        promotion, not one of these. None where every reference held now is the subject's."""
        ...


@dataclass(frozen=True, slots=True)
class ChangeNotice:
    """One rejection of this engagement's work, as it is shown until dismissed or expired."""

    decision: DecisionRecord
    rejected: tuple[tuple[DecidedChange, RejectedAs], ...]
    expires_at: datetime

    @property
    def notice_id(self) -> str:
        return self.decision.decision_id

    @property
    def subject_id(self) -> str:
        return self.notice_id

    @property
    def tip(self) -> str:
        """The tip of the rejected branch: what the reviewer decided on."""
        return self.decision.tip

    @property
    def rejected_at(self) -> datetime:
        return _decided_at(self.decision)


def rejections(
    decisions: Iterable[DecisionRecord], *, is_ours: Callable[[DecisionRecord], bool], days: int,
    recorded_as_change: Callable[[str], bool],
) -> tuple[ChangeNotice, ...]:
    """Every rejection of this engagement's work the decision records still hold, shown or not; in the order
    decided. What a rejection asks of the engagement — a promotion to take back — lasts as long as its record,
    not as long as its notice is shown."""
    held = (
        ChangeNotice(
            decision,
            tuple((change, "change" if recorded_as_change(change.key.artifact_id) else "promotion")
                  for change in decision.changes),
            _decided_at(decision) + timedelta(days=days),
        )
        for decision in decisions
        if decision.verdict == "reject" and is_ours(decision)
    )
    return tuple(sorted(held, key=notice_position))


def is_shown(notice: ChangeNotice, *, dismissed: frozenset[str], now: datetime) -> bool:
    """Whether the engagement is still shown `notice`: not dismissed, not expired."""
    return notice.notice_id not in dismissed and notice.expires_at > now


def _decided_at(decision: DecisionRecord) -> datetime:
    return datetime.fromisoformat(decision.decided_at.replace("Z", "+00:00"))


def notice_row(notice: ChangeNotice, *, shown: bool, take_back_left: bool) -> dict[str, object]:
    """A notice as both surfaces answer it, whether it is still shown (not dismissed, not expired), and whether
    any promotion it names can still be taken back."""
    decision = notice.decision
    return {
        "notice_id": notice.notice_id, "shown": shown, "take_back_left": take_back_left,
        "review_id": decision.review_id,
        "decided_by": decision.decided_by,
        "decided_at": decision.decided_at, "reason": decision.reason,
        "expires_at": notice.expires_at.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "changes": [{**key_row(change.key), "name": change.name, "rejected_as": rejected_as}
                    for change, rejected_as in notice.rejected],
    }


def notice_position(notice: ChangeNotice) -> tuple[str, str]:
    """In the order the rejections were decided, as `notices` answers them."""
    return (notice.decision.decided_at, notice.notice_id)
