"""A rejected promotion can be taken back after its notice is dismissed or has expired, and until then cleanup
leaves its reference alone. [B192]

Showing a notice is display; what the rejection leaves to do is a fact of the decision record. Cleanup once asked
the shown notices which references stand for work that can come back, and take-back acted on a shown notice only:
dismissing the notice, or waiting out `reviews.rejection_notice_days`, left the reference to be deleted as broken
and the artifact on the rejected branch alone.
"""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest

from src.infrastructure.enterprise_review.change_notice_store import awaiting_take_back, clear_notice
from src.infrastructure.rest.contracts.connections import BrokenReferenceCleanupResponse
from tests.infrastructure.promotion.test_a_rejected_promotion_is_taken_back import _promote_and_have_it_rejected
from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, owned_relations, reference_to


def _rejected_and_put_away(workspace, tmp_path: Path):  # noqa: ANN202
    """`PROMOTED` promoted, rejected whole, and the enterprise checkout back on `main`."""
    _client, _engagement, enterprise, repo = workspace
    notice = _promote_and_have_it_rejected(workspace, tmp_path, STATED)
    git(enterprise, "checkout", "-q", "main")
    repo.refresh()
    return notice


def _cleanup_over_rest(*, dry_run: bool) -> dict[str, object]:
    from src.infrastructure.rest.routers.connections.router import CleanupBrokenRefsBody
    from src.infrastructure.rest.routers.connections.router import cleanup_broken_refs as rest_cleanup

    return BrokenReferenceCleanupResponse.model_validate(
        rest_cleanup(CleanupBrokenRefsBody(dry_run=dry_run))
    ).model_dump()


@pytest.mark.verifies("REQ@1796829054.ssictCM")
def test_cleanup_keeps_the_reference_of_a_dismissed_notice_and_says_where_it_comes_back_from(
    relations_workspace, tmp_path: Path,
) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _rejected_and_put_away(relations_workspace, tmp_path)
    reference = reference_to(engagement, PROMOTED).artifact_id
    clear_notice(repo, None, notice.notice_id)

    report = _cleanup_over_rest(dry_run=False)

    assert report["broken_grfs"] == [] and report["actions"] == []
    (kept,) = report["awaiting_take_back"]
    assert (kept["reference_id"], kept["notice_id"], kept["notice_shown"]) == (reference, notice.notice_id, False)
    assert notice.decision.review_id in kept["restore_from"] and notice.notice_id in kept["restore_from"]
    assert reference_to(engagement, PROMOTED) is not None


def test_a_reference_awaits_take_back_after_its_notice_expires(relations_workspace, tmp_path: Path) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _rejected_and_put_away(relations_workspace, tmp_path)
    reference = reference_to(engagement, PROMOTED).artifact_id

    expired = awaiting_take_back(repo, None, now=notice.expires_at + timedelta(days=1))
    shown = awaiting_take_back(repo, None, now=datetime.now(UTC))

    assert expired[reference].notice_id == notice.notice_id and expired[reference].notice_shown is False
    assert shown[reference].notice_shown is True


def test_a_dismissed_notice_is_taken_back_the_same_way_on_rest_and_mcp(relations_workspace, tmp_path: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, _repo = relations_workspace
    before = owned_relations(engagement)
    notice = _rejected_and_put_away(relations_workspace, tmp_path)
    assert client.delete(f"/api/change-notices/{notice.notice_id}").status_code == 200
    address = f"/api/change-notices/{notice.notice_id}/take-back"

    asked = client.post(address, json={})
    by_tool = mcp.artifact_take_back_promotions(
        notice.notice_id, repo_root=str(engagement), enterprise_root=str(enterprise),
    )

    assert asked.status_code == 200, asked.text
    assert asked.json() == by_tool, "one answer on both surfaces"
    assert [one["artifact_id"] for one in asked.json()["taken_back"]] == [PROMOTED]

    done = client.post(address, json={"dry_run": False}).json()

    assert done["executed"], done
    assert owned_relations(engagement) == before
    assert reference_to(engagement, PROMOTED) is None
    again = mcp.artifact_take_back_promotions(
        notice.notice_id, dry_run=False, repo_root=str(engagement), enterprise_root=str(enterprise),
    )
    assert (again["executed"], again["taken_back"]) == (False, []), "nothing is left to take back"


def test_the_list_names_a_dismissed_notice_while_its_promotions_can_come_back(
    relations_workspace, tmp_path: Path,
) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, _enterprise, _repo = relations_workspace
    notice = _rejected_and_put_away(relations_workspace, tmp_path)
    client.delete(f"/api/change-notices/{notice.notice_id}")

    def listed(**query: str) -> list[tuple[str, bool]]:
        items = client.get("/api/change-notices", params=query).json()["items"]
        return [(one["notice_id"], one["shown"]) for one in items]

    assert listed() == []
    assert listed(with_take_back_left="true") == [(notice.notice_id, False)]
    by_tool = mcp.artifact_list_change_notices(with_take_back_left=True, repo_root=str(engagement))
    assert [(one["notice_id"], one["shown"]) for one in by_tool["items"]] == [(notice.notice_id, False)]

    client.post(f"/api/change-notices/{notice.notice_id}/take-back", json={"dry_run": False})

    assert listed(with_take_back_left="true") == [], "nothing is left to take back"
