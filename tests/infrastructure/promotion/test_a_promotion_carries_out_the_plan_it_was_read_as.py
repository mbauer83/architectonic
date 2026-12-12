"""An execution over a plan that changed since it was read is refused, naming what changed. [B192]

Execution plans again from the selection. Where the enterprise came to hold an entity like the selected one
between the plan read and the execution, the read plan added the entity and the executed one met a conflict,
kept the enterprise's version for want of a resolution, and replaced the engagement's entity with a reference
to it — answering success, with nothing to say the plan was not the one read.
"""

from __future__ import annotations

import pytest

from src.infrastructure.write.artifact_write.promote_plan_digest import NOT_COMPARED
from tests.support.git_workflow_fixtures import git, write_entity
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, reference_to

#: The enterprise's own entity of the same type and name as `PROMOTED`.
_LIKE_IT = "REQ@1000000811.PrmE.promoted-requirement"
_SELECTION = {"entity_ids": [PROMOTED], "relation_outcomes": STATED}


def _read_the_plan(client) -> dict:
    read = client.post("/api/promote/plan", json=_SELECTION).json()
    assert read["entities_to_add"] == [PROMOTED] and read["conflicts"] == []
    return read


def _the_enterprise_comes_to_hold_one_like_it(enterprise, repo) -> None:
    write_entity(enterprise, _LIKE_IT, "Promoted Requirement")
    git(enterprise, "add", "-A")
    git(enterprise, "commit", "-q", "-m", "a requirement of the same name, meanwhile")
    repo.refresh()


def test_an_execution_over_a_changed_plan_is_refused_on_rest_and_mcp(relations_workspace) -> None:
    from src.infrastructure.mcp.artifact_mcp.write.promote import artifact_promote_to_enterprise

    client, engagement, enterprise, repo = relations_workspace
    read = _read_the_plan(client)
    _the_enterprise_comes_to_hold_one_like_it(enterprise, repo)
    status = git(engagement, "status", "--short"), git(enterprise, "status", "--short")

    refused = client.post("/api/promote/execute", json={**_SELECTION, "plan_digest": read["plan_digest"],
                                                         "dry_run": False})

    assert refused.status_code == 409, refused.text
    assert "the entities added" in refused.text and "the conflicts" in refused.text
    assert "Nothing was written" in refused.text
    with pytest.raises(ValueError, match="changed since it was read"):
        artifact_promote_to_enterprise(
            entity_id=PROMOTED, relation_outcomes=STATED, plan_digest=read["plan_digest"], dry_run=False,
            repo_root=str(engagement), enterprise_root=str(enterprise),
        )
    assert (git(engagement, "status", "--short"), git(enterprise, "status", "--short")) == status
    assert reference_to(engagement, PROMOTED) is None


def test_the_plan_read_is_carried_out_and_its_digest_answered(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace
    read = _read_the_plan(client)

    done = client.post("/api/promote/execute", json={**_SELECTION, "plan_digest": read["plan_digest"],
                                                      "dry_run": False}).json()

    assert done["executed"], done
    assert done["plan_digest"] == read["plan_digest"]
    assert NOT_COMPARED not in done["warnings"]


def test_a_caller_may_accept_the_plan_as_it_now_stands(relations_workspace) -> None:
    client, engagement, enterprise, repo = relations_workspace
    read = _read_the_plan(client)
    _the_enterprise_comes_to_hold_one_like_it(enterprise, repo)

    done = client.post("/api/promote/execute", json={
        **_SELECTION, "plan_digest": read["plan_digest"], "accept_current_plan": True, "dry_run": False,
        "conflict_resolutions": [{"engagement_id": PROMOTED, "strategy": "accept_enterprise"}],
    }).json()

    assert done["executed"], done
    assert done["plan_digest"] != read["plan_digest"]
    assert reference_to(engagement, _LIKE_IT) is not None


def test_an_execution_that_states_no_digest_is_warned_that_nothing_was_compared(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace

    done = client.post("/api/promote/execute", json={**_SELECTION, "dry_run": False}).json()

    assert done["executed"], done
    assert NOT_COMPARED in done["warnings"]
