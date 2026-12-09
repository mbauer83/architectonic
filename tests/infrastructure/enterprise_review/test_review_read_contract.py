"""Review reads and their contracts with the repository I/O replaced at its boundary."""

from pathlib import Path

import pytest

from src.application.modeling.review_read import review_detail_row
from src.application.modeling.review_units import ChangeKey, DecidedChange, DecisionRecord
from src.infrastructure.enterprise_review import reviews
from src.infrastructure.rest.contracts.enterprise_reviews import ReviewResponse, StandingCounts
from src.infrastructure.rest.routers.enterprise_reviews import router
from tests.support.api_app import build_api_app


@pytest.mark.parametrize("operation", ["accept", "reject"])
def test_decision_operations_reserve_not_found_for_a_missing_review(operation: str) -> None:
    app = build_api_app(router)
    responses = app.openapi()["paths"][f"/api/reviews/{{review_id}}/{operation}"]["post"]["responses"]

    assert responses["404"]["description"] == "No review has that id"


def test_decided_review_reports_utc_and_no_open_changes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    decision = DecisionRecord(
        decision_id="decision-1",
        review_id="review-1",
        engagement="ENG-TEST",
        tip="proposal",
        verdict="accept",
        decided_by="maintainer",
        decided_at="2026-12-09T10:00:00.001Z",
        changes=(DecidedChange(
            key=ChangeKey("entity", "REQ@1.TestX.test"),
            name="Requirement",
            digest="digest",
            status="added",
            paths=("model/requirement.md",),
        ),),
    )

    def read_git(_root: Path, *args: str) -> tuple[int, str, str]:
        output = "2026-12-09T14:30:00+05:30" if "--format=%cI" in args else "Requested-by: author\n"
        return 0, output, ""

    monkeypatch.setattr(reviews, "run_repo_git", read_git)
    monkeypatch.setattr(reviews, "open_review_branches", lambda _: ())
    monkeypatch.setattr(reviews, "recorded_decisions", lambda _: (decision,))
    monkeypatch.setattr(reviews, "commit_of", lambda *_: "main")
    monkeypatch.setattr(reviews, "merge_base", lambda *_: "base")

    detail = ReviewResponse.model_validate(review_detail_row(reviews.read_review(tmp_path, "review-1")))
    assert detail.submitted_at == "2026-12-09T09:00:00Z"
    assert detail.decisions[0].decided_at == decision.decided_at
    assert detail.counts == StandingCounts(open=0, moved_upstream=0, accepted=1, rejected=0, upstream=0)
    (change,) = detail.changes
    assert change.standing == "accepted"
    assert change.needs == change.needed_by == change.moves_with == []
