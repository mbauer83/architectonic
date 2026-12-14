"""A notice whose promotions were taken back offers nothing more, and a later promotion of the same artifact is
not one the old rejection can take back.

Owner walk 3 (0.14.0): a rejected promotion was taken back, and the artifact was promoted again. The old notice
came back into the list as "dismissed or expired" and offered "Take back into this engagement" once more: the
engagement held a reference for the artifact again, and the notice took any reference to it for its own. Taking
it back would have restored the rejected version and removed the new promotion's reference and enterprise copy.
A repeated take-back answered 200 with nothing done.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

import pytest

from src.application.modeling.promotion_provenance import promotion_provenance
from src.infrastructure.enterprise_review.change_notice_store import (
    NothingToTakeBack,
    listed_notices,
    take_back_notice,
)
from src.infrastructure.git.git_sync import GitSyncManager
from src.infrastructure.git.git_sync_enterprise import sync_enterprise
from tests.infrastructure.promotion.test_a_rejected_promotion_is_taken_back import _promote_and_have_it_rejected
from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, reference_to


def _rows(client, **query: str) -> list[dict[str, object]]:  # noqa: ANN001
    return client.get("/api/change-notices", params=query).json()["items"]


def _taken_back(workspace, tmp_path: Path):  # noqa: ANN001, ANN202
    client, _engagement, enterprise, repo = workspace
    notice = _promote_and_have_it_rejected(workspace, tmp_path, STATED)
    asyncio.run(sync_enterprise(GitSyncManager([]), enterprise))  # the poll returns the checkout to `main`
    assert git(enterprise, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    repo.refresh()
    (row,) = _rows(client)
    assert row["take_back_left"] is True, "a rejected promotion still held as a reference can be taken back"
    done = client.post(f"/api/change-notices/{notice.notice_id}/take-back", json={"dry_run": False}).json()
    assert done["executed"] and done["notice_dismissed"], done
    return notice


def test_a_repeated_take_back_is_refused_the_same_way_on_rest_and_mcp(relations_workspace, tmp_path: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, repo = relations_workspace
    notice = _taken_back(relations_workspace, tmp_path)

    for dry_run in (True, False):
        again = client.post(f"/api/change-notices/{notice.notice_id}/take-back", json={"dry_run": dry_run})
        by_tool = mcp.artifact_take_back_promotions(
            notice.notice_id, dry_run=dry_run, repo_root=str(engagement), enterprise_root=str(enterprise),
        )
        assert again.status_code == 409, again.text
        assert again.json()["detail"]["code"] == "conflict"
        assert by_tool["error"]["code"] == "conflict"
        assert again.json()["detail"]["message"] == by_tool["error"]["message"]
    engagement_name = notice.decision.engagement
    with pytest.raises(NothingToTakeBack):
        take_back_notice(repo, engagement_name, notice.notice_id, dry_run=True)
    assert listed_notices(repo, engagement_name, with_take_back_left=True) == ()


def test_a_later_promotion_of_the_artifact_is_not_the_rejected_one(relations_workspace, tmp_path: Path) -> None:
    client, engagement, enterprise, repo = relations_workspace
    notice = _taken_back(relations_workspace, tmp_path)
    again = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": STATED, "dry_run": False,
    }).json()
    assert again["executed"], again
    repo.refresh()
    reference = reference_to(engagement, PROMOTED)
    assert promotion_provenance(reference.extra).promoted_at, "a promotion records when it was made"

    assert _rows(client, with_take_back_left="true") == [], "the old rejection offers nothing for the new promotion"
    refused = client.post(f"/api/change-notices/{notice.notice_id}/take-back", json={"dry_run": True})
    assert refused.status_code == 409, refused.text
    assert reference_to(engagement, PROMOTED).artifact_id == reference.artifact_id
    assert (enterprise / Path(reference.extra["promoted-from"]["path"])).is_file(), "the new copy stays"
