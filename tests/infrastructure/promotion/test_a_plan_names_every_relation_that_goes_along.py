"""A promotion plan names every relation that is promoted, and names it the same on REST and MCP. [B214]

A promoted entity is replaced by a reference, which owns no directed relation: each relation it owned either
goes along or is one of the plan's leaving relations. Callers were offered a selection of connections all the
same — `connection_ids` on REST, in the GUI and in the tool — which the plan echoed and nothing honoured: the
relations were copied whatever was selected, and the specializations of the unselected ones were never
checked against the enterprise's. There is no such argument now; the plan says what goes.
"""

from __future__ import annotations

from src.domain.artifact_id import stable_conn_id
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID
from tests.support.promotion_relation_fixtures import ASSOCIATION, PROMOTED, STATED, owned_relations, reference_to


def _planned(client) -> dict:
    answered = client.post("/api/promote/plan", json={"entity_ids": [PROMOTED], "relation_outcomes": STATED})
    assert answered.status_code == 200, answered.text
    return answered.json()


def test_the_plan_names_the_relations_that_go_along_without_being_told_any(relations_workspace) -> None:
    client, engagement, _enterprise, _repo = relations_workspace
    reference = reference_to(engagement, ENT_ENTITY_ID).artifact_id

    plan = _planned(client)

    assert plan["connection_ids"] == [f"{PROMOTED}---{reference}@@{ASSOCIATION}"]
    leaving = {stable_conn_id(one["connection_id"]) for one in plan["leaving_relations"]}
    owned = {
        stable_conn_id(f"{PROMOTED}---{one['target_entity']}@@{one['connection_type']}")
        for one in owned_relations(engagement)[PROMOTED]
    }
    assert leaving and {stable_conn_id(one) for one in plan["connection_ids"]} | leaving == owned, (
        "every relation the entity owns is one or the other"
    )


def test_the_tool_answers_the_plan_rest_answers(relations_workspace) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, _repo = relations_workspace

    by_tool = mcp.artifact_promote_to_enterprise(
        entity_id=PROMOTED, relation_outcomes=STATED, repo_root=str(engagement), enterprise_root=str(enterprise),
    )

    assert by_tool.pop("dry_run") is True
    assert by_tool == _planned(client)
