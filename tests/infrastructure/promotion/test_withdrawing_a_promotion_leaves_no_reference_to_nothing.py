"""Withdrawing the enterprise changes a promotion made, before any review, takes the promotion back. [B192]

A promotion replaces each engagement artifact with a reference to its copy on the enterprise working branch.
Discarding that branch (`POST /api/sync/enterprise/withdraw`, MCP `artifact_withdraw_changes`) removes the
copies; the same act restores each original in the engagement and removes its reference, and the answer names
each promotion taken back. Without `confirm`, the answer names them beforehand and nothing is done.
"""

from __future__ import annotations

from pathlib import Path

from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import DIRECTED, PROMOTED, STATED, owned_relations, reference_to

_ENTITY = Path("model/motivation/requirement") / f"{PROMOTED}.md"


def _promote_and_save(client) -> None:  # noqa: ANN001
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": STATED, "dry_run": False,
    }).json()
    assert done["executed"], done
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200


def test_withdrawing_a_saved_promotion_leaves_the_artifact_somewhere(relations_workspace) -> None:
    client, engagement, enterprise, repo = relations_workspace
    _promote_and_save(client)

    withdrawn = client.post("/api/sync/enterprise/withdraw", json={"confirm": True})
    repo.refresh()

    held_by_the_enterprise = (enterprise / _ENTITY).is_file()
    held_by_the_engagement = (engagement / _ENTITY).is_file()
    assert held_by_the_enterprise or held_by_the_engagement, (
        f"withdraw answered {withdrawn.status_code}; the engagement still refers to it: "
        f"{reference_to(engagement, PROMOTED) is not None}; branch {git(enterprise, 'branch', '--show-current')}"
    )


def test_a_withdrawal_names_the_promotion_it_takes_back(relations_workspace) -> None:
    client, engagement, enterprise, repo = relations_workspace
    _promote_and_save(client)

    withdrawn = client.post("/api/sync/enterprise/withdraw", json={"confirm": True})
    repo.refresh()

    assert withdrawn.status_code == 200, withdrawn.text
    assert (engagement / _ENTITY).is_file()
    assert not (enterprise / _ENTITY).is_file()
    assert reference_to(engagement, PROMOTED) is None
    answer = withdrawn.json()
    assert [one["artifact_id"] for one in answer["taken_back"]] == [PROMOTED], answer
    assert [one["artifact_id"] for one in answer["promotions_to_take_back"]] == [PROMOTED]
    assert answer["not_taken_back"] == [], answer


def test_a_withdrawal_takes_back_the_relations_the_promotion_moved(relations_workspace) -> None:
    client, engagement, _enterprise, repo = relations_workspace
    _promote_and_save(client)

    assert client.post("/api/sync/enterprise/withdraw", json={"confirm": True}).status_code == 200
    repo.refresh()

    restored = {
        f"{PROMOTED}---{section.get('target_entity')}@@{section.get('connection_type')}"
        for section in owned_relations(engagement).get(PROMOTED, [])
    }
    assert DIRECTED in restored, restored


def test_an_unconfirmed_withdrawal_names_the_promotions_a_withdrawal_would_take_back_and_does_nothing(
    relations_workspace,
) -> None:
    client, engagement, enterprise, _repo = relations_workspace
    _promote_and_save(client)
    branch = git(enterprise, "branch", "--show-current")

    preview = client.post("/api/sync/enterprise/withdraw", json={})

    assert preview.status_code == 200, preview.text
    answer = preview.json()
    assert answer["dry_run"] is True
    assert answer["discarded_branch"] == branch
    assert [(one["artifact_id"], one["kind"]) for one in answer["promotions_to_take_back"]] == [(PROMOTED, "entity")]
    assert git(enterprise, "branch", "--show-current") == branch
    assert reference_to(engagement, PROMOTED) is not None
    assert not (engagement / _ENTITY).is_file()


def test_the_mcp_withdrawal_takes_the_promotion_back_too(relations_workspace) -> None:
    from src.infrastructure.mcp.artifact_mcp.write.sync_ops import artifact_withdraw_changes

    client, engagement, _enterprise, repo = relations_workspace
    _promote_and_save(client)

    preview = artifact_withdraw_changes()
    assert preview["ok"], preview
    assert "1 promotion(s)" in str(preview["message"])
    answer = artifact_withdraw_changes(confirm=True)
    repo.refresh()

    assert answer["ok"], answer
    assert (engagement / _ENTITY).is_file()
    assert reference_to(engagement, PROMOTED) is None
    assert "1 promotion(s) taken back" in str(answer["message"])
