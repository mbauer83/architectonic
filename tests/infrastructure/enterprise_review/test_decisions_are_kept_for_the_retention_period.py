"""The decision records are kept for one retention period, and compacted at most once a day. [B162]

Compaction writes a new root commit holding only the decisions within retention, pushed with a lease on the
branch's last known value; the history before it becomes unreachable.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.application.modeling.review_units import ChangeKey, DecidedChange, DecisionRecord
from src.infrastructure.enterprise_review.decision_compaction import compact_when_due
from src.infrastructure.enterprise_review.decision_records import DECISIONS_REF, record_decision, recorded_decisions
from tests.support.git_workflow_fixtures import git
from tests.support.review_branch_fixtures import fresh_clone

NOW = datetime(2027, 12, 8, 12, 0, tzinfo=UTC)


def _decision(decision_id: str, decided_at: datetime) -> DecisionRecord:
    return DecisionRecord(
        decision_id=decision_id, review_id="20261208-091402", tip="7be01d4", engagement="ENG-PAYMENTS",
        verdict="reject", decided_by="r.hahn", decided_at=decided_at.strftime("%Y-%m-%dT%H:%M:%S.000Z"),
        changes=(DecidedChange(ChangeKey("entity", "REQ@1.A.a"), "d", "A", "added", ("model/a.md",)),), reason="No.",
    )


def test_decisions_past_retention_go_and_the_rest_stay(submission_workspace, tmp_path: Path) -> None:
    _engagement, enterprise, _repo = submission_workspace
    reviewer = fresh_clone(enterprise, tmp_path / "reviewer")
    record_decision(reviewer, _decision("old", NOW - timedelta(days=400)))
    record_decision(reviewer, _decision("new", NOW - timedelta(days=10)))

    dropped = compact_when_due(reviewer, now=NOW)

    other = fresh_clone(enterprise, tmp_path / "other")
    git(other, "fetch", "-q", "origin")
    assert dropped == 1
    assert [record.decision_id for record in recorded_decisions(other)] == ["new"]
    assert git(other, "rev-list", "--count", DECISIONS_REF) == "1", "the history before the compaction is gone"


def test_compaction_runs_at_most_once_a_day(submission_workspace, tmp_path: Path) -> None:
    _engagement, enterprise, _repo = submission_workspace
    reviewer = fresh_clone(enterprise, tmp_path / "reviewer")
    record_decision(reviewer, _decision("new", NOW - timedelta(days=10)))

    assert compact_when_due(reviewer, now=NOW) == 0
    record_decision(reviewer, _decision("old", NOW - timedelta(days=400)))

    assert compact_when_due(reviewer, now=NOW + timedelta(hours=2)) is None
    assert compact_when_due(reviewer, now=NOW + timedelta(days=1, hours=1)) == 1
