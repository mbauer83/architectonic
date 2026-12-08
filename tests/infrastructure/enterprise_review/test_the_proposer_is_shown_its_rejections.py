"""The proposing engagement is shown each rejection of its work until it dismisses it or it expires. [B162]

One notice per rejection decision, read from the decision records; the changes it names say whether the
engagement had recorded them as changes or promoted them. Dismissing is for the engagement, and the rejected
change keeps its reason after the notice goes.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.application.modeling.proposed_change import REJECTION_REASON
from src.infrastructure.enterprise_review.change_notice_store import NoSuchNotice, clear_notice, shown_notices
from src.infrastructure.enterprise_review.review_accept import ChosenChange
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import read_reviews
from src.infrastructure.rest.routers import state
from src.infrastructure.rest.routers.change_notices import router
from src.infrastructure.write.artifact_write.integration_cleanup import close_integrated_changes
from tests.support.api_app import build_api_app
from tests.support.change_submission_fixtures import record_a_change, reviewer_clone, submit
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git


@pytest.fixture
def rejected(submission_workspace, tmp_path: Path):  # noqa: ANN201
    engagement, enterprise, repo = submission_workspace
    change_id = record_a_change(engagement, repo, "Wording proposed")
    submit(engagement, enterprise, repo, change_id)
    repo.refresh()
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    remainder = [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()]
    reject_changes(reviewer, review.review_id, remainder, reason="Remodelled elsewhere.")
    git(enterprise, "fetch", "-q", "--prune", "origin")
    return engagement, enterprise, repo, change_id


def test_a_rejection_is_shown_with_its_reason_and_what_it_named(rejected) -> None:
    _engagement, _enterprise, repo, _change_id = rejected

    (notice,) = shown_notices(repo, None)

    assert notice.decision.reason == "Remodelled elsewhere."
    assert [(change.key.artifact_id, how) for change, how in notice.rejected] == [(ENT_ENTITY_ID, "change")]


def test_a_dismissed_notice_goes_and_the_change_keeps_its_reason(rejected) -> None:
    _engagement, _enterprise, repo, change_id = rejected
    close_integrated_changes(repo)
    (notice,) = shown_notices(repo, None)

    clear_notice(repo, None, notice.notice_id)
    repo.refresh()

    assert shown_notices(repo, None) == ()
    record = repo.get_entity(change_id)
    assert record is not None and record.extra[REJECTION_REASON] == "Remodelled elsewhere."
    with pytest.raises(NoSuchNotice):
        clear_notice(repo, None, notice.notice_id)


def test_a_notice_expires_after_the_days_the_deployment_sets(rejected) -> None:
    _engagement, _enterprise, repo, _change_id = rejected
    later = datetime.now(UTC) + timedelta(days=91)

    assert shown_notices(repo, None, now=later) == ()
    assert len(shown_notices(repo, None, now=later - timedelta(days=2))) == 1


def test_rest_lists_and_dismisses_the_notice(rejected) -> None:
    engagement, enterprise, repo, _change_id = rejected
    state.init_state(repo, engagement, enterprise)
    client = TestClient(build_api_app(router))

    (listed,) = client.get("/api/change-notices").json()["items"]
    dismissed = client.delete(f"/api/change-notices/{listed['notice_id']}")

    assert listed["reason"] == "Remodelled elsewhere." and listed["changes"][0]["rejected_as"] == "change"
    assert dismissed.status_code == 200, dismissed.text
    assert client.get("/api/change-notices").json()["items"] == []
    assert client.delete(f"/api/change-notices/{listed['notice_id']}").status_code == 404
