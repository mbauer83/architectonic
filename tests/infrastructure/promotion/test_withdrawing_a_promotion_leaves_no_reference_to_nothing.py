"""Withdrawing the enterprise changes a promotion made, before any review, leaves the engagement holding the
artifact. [B192]

A promotion replaces each engagement artifact with a reference to its copy on the enterprise working branch.
Discarding that branch (`POST /api/sync/enterprise/withdraw`, MCP `artifact_withdraw_changes`) removes the
copies; the engagement must not be left with references to nothing and the originals gone. It is: this
reproduces, and is held as an expected failure until it is built (0.14.0 promotion findings, item 6).
"""

from __future__ import annotations

from pathlib import Path

import pytest

from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, reference_to

_ENTITY = Path("model/motivation/requirement") / f"{PROMOTED}.md"


@pytest.mark.xfail(strict=True, reason="withdrawing discards the copies and keeps the references (B192 item 6)")
def test_withdrawing_a_saved_promotion_leaves_the_artifact_somewhere(relations_workspace) -> None:
    client, engagement, enterprise, repo = relations_workspace
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": STATED, "dry_run": False,
    }).json()
    assert done["executed"], done
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200

    withdrawn = client.post("/api/sync/enterprise/withdraw", json={"confirm": True})
    repo.refresh()

    held_by_the_enterprise = (enterprise / _ENTITY).is_file()
    held_by_the_engagement = (engagement / _ENTITY).is_file()
    assert held_by_the_enterprise or held_by_the_engagement, (
        f"withdraw answered {withdrawn.status_code}; the engagement still refers to it: "
        f"{reference_to(engagement, PROMOTED) is not None}; branch {git(enterprise, 'branch', '--show-current')}"
    )
