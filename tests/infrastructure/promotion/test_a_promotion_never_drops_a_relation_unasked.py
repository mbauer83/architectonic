"""A promotion names every owned relation that cannot go along, and each gets one outcome. [B214]

A promoted entity is replaced by a reference, which is never the source of a directed relation. A relation it
owned to an entity that stays in the engagement is therefore listed in the plan: re-homed with the engagement
entity where it says the same of both ends, and otherwise downgraded to an association or left behind — as
stated per relation, with the plan refused while one is owed. The reference records where the artifact lay and
the original of each such relation.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.promotion_provenance import promotion_provenance
from src.infrastructure.write.artifact_write._promote_file_ops import rewrite_outgoing
from src.infrastructure.write.artifact_write.promote_leaving_relations import (
    EngagementEntities,
    RelationLeftUndecided,
    leaving_relations,
    refusing_what_was_not_decided,
)
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git
from tests.support.promotion_relation_fixtures import (
    AGGREGATION,
    ASSOCIATION,
    DIRECTED,
    DOWNGRADED_END,
    INFLUENCE,
    LEFT_BEHIND_END,
    OTHER_DIRECTED,
    POINTS_AT_PROMOTED,
    PROMOTED,
    STATED,
    SYMMETRIC,
    SYMMETRIC_END,
    owned_relations,
    reference_to,
    write_relations,
)


def _plan(client, **body: object) -> dict:
    answered = client.post("/api/promote/plan", json={"entity_ids": [PROMOTED], **body})
    assert answered.status_code == 200, answered.text
    return answered.json()


def _by_id(plan: dict) -> dict[str, dict]:
    return {row["connection_id"]: row for row in plan["leaving_relations"]}


def test_the_plan_lists_each_relation_that_leaves_with_what_may_be_stated(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace

    listed = _by_id(_plan(client))

    assert set(listed) == {SYMMETRIC, DIRECTED, OTHER_DIRECTED}, "the relation to the enterprise artifact goes along"
    assert (listed[SYMMETRIC]["outcome"], listed[SYMMETRIC]["choices"]) == ("rehome", [])
    assert listed[DIRECTED]["choices"] == ["downgrade", "leave_behind"]
    assert listed[DIRECTED]["stand_in"] == ASSOCIATION and listed[DIRECTED]["outcome"] is None
    assert listed[DIRECTED]["target_name"] == "Influenced Requirement"


@pytest.mark.verifies("REQ@1796829054.ssictCM")
def test_a_plan_with_a_relation_nobody_decided_is_refused_naming_it(relations_workspace) -> None:
    client, engagement, _enterprise, _repo = relations_workspace
    before = owned_relations(engagement)

    plan = _plan(client, relation_outcomes={DIRECTED: "downgrade"})
    refused = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": {DIRECTED: "downgrade"}, "dry_run": False,
    }).json()

    (error,) = [one for one in plan["schema_errors"] if "relation_outcomes" in one]
    assert OTHER_DIRECTED in error and DIRECTED not in error, "only the relation still owed is named"
    assert refused["executed"] is False and OTHER_DIRECTED in refused["verification_errors"][0]
    assert owned_relations(engagement) == before and reference_to(engagement, PROMOTED) is None


def test_adding_the_target_to_the_selection_carries_the_relation_along(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace

    listed = _by_id(_plan(client, entity_ids=[PROMOTED, DOWNGRADED_END, LEFT_BEHIND_END]))

    assert set(listed) == {SYMMETRIC}


def test_carrying_out_gives_each_relation_its_outcome_and_records_the_originals(relations_workspace) -> None:
    client, engagement, enterprise, _repo = relations_workspace
    promoted_on = git(engagement, "rev-parse", "HEAD")

    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": STATED, "dry_run": False,
    }).json()

    assert done["executed"] is True, done
    reference = reference_to(engagement, PROMOTED)
    assert reference is not None
    now = owned_relations(engagement)
    assert now[SYMMETRIC_END] == [{
        "connection_type": ASSOCIATION, "target_entity": reference.artifact_id,
        "description": "Considered together.", "src_multiplicity": "0..*", "tgt_multiplicity": "1",
    }], "the relation itself, seen from its other end"
    assert now[DOWNGRADED_END] == [{
        "connection_type": ASSOCIATION, "target_entity": reference.artifact_id, "description": "Shapes it.",
    }]
    assert LEFT_BEHIND_END not in now and PROMOTED not in now
    assert [one["target_entity"] for one in now[POINTS_AT_PROMOTED]] == [reference.artifact_id]
    assert [one["target_entity"] for one in owned_relations(enterprise)[PROMOTED]] == [ENT_ENTITY_ID]

    provenance = promotion_provenance(reference.extra)
    assert provenance is not None
    assert provenance.path == f"model/motivation/requirement/{PROMOTED}.md" and provenance.commit == promoted_on
    assert {(one.outcome, one.connection_type, one.target, one.stand_in) for one in provenance.relations} == {
        ("rehome", ASSOCIATION, SYMMETRIC_END, ""), ("downgrade", INFLUENCE, DOWNGRADED_END, ASSOCIATION),
        ("leave_behind", AGGREGATION, LEFT_BEHIND_END, ""),
    }
    influence = next(one for one in provenance.relations if one.connection_type == INFLUENCE)
    assert influence.section["metadata"] == {"strength": "+"} and influence.section["description"] == "Shapes it."


def test_a_downgrade_is_not_offered_where_the_association_is_already_stated(relations_workspace) -> None:
    client, engagement, _enterprise, repo = relations_workspace
    write_relations(engagement, DOWNGRADED_END, [{"connection_type": ASSOCIATION, "target_entity": PROMOTED}])
    repo.refresh()

    listed = _by_id(_plan(client))

    assert listed[DIRECTED]["choices"] == ["leave_behind"] and listed[DIRECTED]["stand_in"] is None


def test_a_stated_outcome_that_names_no_leaving_relation_is_reported(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace
    stray = f"{PROMOTED}---{ENT_ENTITY_ID}@@{ASSOCIATION}"

    plan = _plan(client, relation_outcomes={**STATED, stray: "leave_behind"})

    assert any(stray in warning for warning in plan["warnings"])
    assert not any("relation_outcomes" in error for error in plan["schema_errors"])


class _NoAssociation:
    """An ontology in which nothing says the same of both ends, so no stand-in can be offered."""

    def is_symmetric(self, conn_type: str) -> bool:
        return False

    def permissible_connection_types(self, source_type: str, target_type: str) -> list[str]:
        return [INFLUENCE]


def test_only_leaving_behind_is_offered_where_the_ontology_permits_no_association(tmp_path: Path) -> None:
    source = tmp_path / "model" / "motivation" / "requirement" / f"{PROMOTED}.md"
    source.parent.mkdir(parents=True)
    write_relations(tmp_path, PROMOTED, [{"connection_type": INFLUENCE, "target_entity": DOWNGRADED_END}])

    (relation,) = leaving_relations(
        [PROMOTED],
        entities=EngagementEntities(
            file_of=lambda entity_id: source if entity_id == PROMOTED else None,
            name_of=lambda entity_id: entity_id, type_of=lambda _entity_id: "requirement",
        ),
        goes_along=lambda _target: False, semantics=_NoAssociation(),  # type: ignore[arg-type]
        stated={DIRECTED: "downgrade"},
    )

    assert relation.choices == ("leave_behind",)
    assert relation.outcome is None, "a downgrade nobody offered is no outcome"


def test_a_rewrite_refuses_a_relation_its_plan_did_not_decide() -> None:
    content = (
        f"---\nsource-entity: {PROMOTED}\n---\n\n<!-- §connections -->\n\n"
        f"### {INFLUENCE} → {DOWNGRADED_END}\n\nShapes it.\n"
    )

    with pytest.raises(RelationLeftUndecided, match="nothing was promoted"):
        rewrite_outgoing(
            content, resolve_target=lambda _target: None, on_leaving=refusing_what_was_not_decided(PROMOTED, []),
        )


def test_mcp_answers_the_same_list_and_takes_the_same_choice(relations_workspace) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    _client, engagement, enterprise, _repo = relations_workspace
    asked = {"entity_id": PROMOTED, "dry_run": True, "repo_root": str(engagement), "enterprise_root": str(enterprise)}

    unstated = mcp.artifact_promote_to_enterprise(**asked)
    stated = mcp.artifact_promote_to_enterprise(**asked, relation_outcomes=STATED)

    assert {row["connection_id"]: row["outcome"] for row in unstated["leaving_relations"]} == {
        SYMMETRIC: "rehome", DIRECTED: None, OTHER_DIRECTED: None,
    }
    assert any(DIRECTED in error and OTHER_DIRECTED in error for error in unstated["schema_errors"])
    assert {row["connection_id"]: row["outcome"] for row in stated["leaving_relations"]} == {
        SYMMETRIC: "rehome", DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind",
    }
    assert not any("relation_outcomes" in error for error in stated["schema_errors"])
    with pytest.raises(ValueError, match="relation_outcomes"):
        mcp.artifact_promote_to_enterprise(**asked, relation_outcomes={DIRECTED: "reverse"})


def test_rest_refuses_a_choice_outside_the_two(relations_workspace) -> None:
    client, _engagement, _enterprise, _repo = relations_workspace

    answered = client.post("/api/promote/plan", json={
        "entity_ids": [PROMOTED], "relation_outcomes": {DIRECTED: "reverse"},
    })

    assert answered.status_code == 422
