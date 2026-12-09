"""What the review writes, it reads back as written: trailers and decision records. [B162]

Stated over what each syntax permits, not over what the writer emits today: any engagement name and login a
trailer value may hold (one line, no surrounding space), and any reason a reviewer may type — several lines,
quotes, colons, a leading dash, characters outside ASCII.
"""

from __future__ import annotations

from hypothesis import given
from hypothesis import strategies as st

from src.application.modeling.enterprise_review import ChangeStatus
from src.application.modeling.review_units import ChangeKey, DecidedChange, DecisionRecord
from src.infrastructure.enterprise_review.decision_records import read, written
from src.infrastructure.git.commit_trailers import (
    ENGAGEMENT_TRAILER,
    REQUESTED_BY_TRAILER,
    trailer,
    trailer_values,
    with_trailers,
)

_ONE_LINE = st.text(st.characters(blacklist_categories=("Cc", "Cs", "Zl", "Zp")), min_size=1, max_size=40).map(
    str.strip,
).filter(bool)


@given(engagement=_ONE_LINE, login=_ONE_LINE, message=st.text(max_size=200))
def test_a_trailer_reads_back_what_was_written(engagement: str, login: str, message: str) -> None:
    composed = with_trailers(message or "Promoted work", login, [trailer(ENGAGEMENT_TRAILER, engagement)])

    assert trailer_values(composed, ENGAGEMENT_TRAILER) == (engagement,)
    assert trailer_values(composed, REQUESTED_BY_TRAILER) == (login,)


def test_a_message_without_a_trailer_block_gives_nothing() -> None:
    assert trailer_values("Promoted work\n\nEngagement is a word in prose here.", ENGAGEMENT_TRAILER) == ()


@given(
    reason=st.text(max_size=300), engagement=_ONE_LINE, decided_by=_ONE_LINE,
    names=st.lists(st.text(max_size=40), min_size=1, max_size=4), verdict=st.sampled_from(["accept", "reject"]),
    status=st.sampled_from(["added", "changed", "removed"]),
)
def test_a_decision_record_reads_back_what_was_written(
    reason: str, engagement: str, decided_by: str, names: list[str], verdict: str, status: ChangeStatus,
) -> None:
    record = DecisionRecord(
        decision_id="20261208T112044Z-8c21", review_id="20261208-091402", tip="7be01d4", engagement=engagement,
        verdict="accept" if verdict == "accept" else "reject", decided_by=decided_by,
        decided_at="2026-12-08T11:20:44Z",
        changes=tuple(
            DecidedChange(
                ChangeKey("relation", f"REQ@1.A---REQ@{n}.B@@archimate-association"), f"d{n}", name, status,
                (f"model/{name}.outgoing.md",),
            )
            for n, name in enumerate(names)
        ),
        reason=reason if verdict == "reject" else "", commit="c93f12a" if verdict == "accept" else "",
    )

    assert read(written(record)) == record
