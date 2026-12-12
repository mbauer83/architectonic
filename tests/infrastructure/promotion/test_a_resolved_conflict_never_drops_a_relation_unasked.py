"""A promoted entity the enterprise already holds keeps every relation it owned, however it is resolved. [B214]

Where an engagement entity matches an enterprise one, the engagement's is replaced by a reference to the
enterprise's whichever version is kept, so the relations it owned are held to the rule of any promotion: one
whose target the enterprise holds goes along and is owned by the enterprise entity, one whose target stays in
the engagement gets its stated outcome and its original is recorded on the reference — and the reference
names the enterprise entity, which is the artifact it stands for.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.promotion_provenance import promotion_provenance
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git, write_entity
from tests.support.promotion_relation_fixtures import (
    AGGREGATION,
    ASSOCIATION,
    DOWNGRADED_END,
    INFLUENCE,
    LEFT_BEHIND_END,
    POINTS_AT_PROMOTED,
    PROMOTED,
    STATED,
    SYMMETRIC_END,
    owned_relations,
    reference_to,
    write_relations,
)

#: The enterprise's own entity of the same type and name as `PROMOTED`: what makes the promotion a conflict.
HELD = "REQ@1000000811.PrmE.promoted-requirement"
ADDED_ALONGSIDE = "REQ@1000000812.PrmN.requirement-promoted-alongside"

STRATEGIES = ("accept_enterprise", "accept_engagement", "merge")


def _held_by_the_enterprise(enterprise: Path, repo, relations: list[dict[str, object]] | None = None) -> None:
    write_entity(enterprise, HELD, "Promoted Requirement")
    if relations:
        write_relations(enterprise, HELD, relations)
    git(enterprise, "add", "-A")
    git(enterprise, "commit", "-q", "-m", "the enterprise holds a requirement of the same name")
    repo.refresh()


def _resolve(client, strategy: str, *, entity_ids: tuple[str, ...] = (PROMOTED,)) -> dict:
    resolution: dict[str, object] = {"engagement_id": PROMOTED, "strategy": strategy}
    if strategy == "merge":
        resolution["merged_fields"] = {"version": "0.2.0"}
    answered = client.post("/api/promote/execute", json={
        "entity_ids": list(entity_ids), "relation_outcomes": STATED, "dry_run": False,
        "conflict_resolutions": [resolution],
    })
    assert answered.status_code == 200, answered.text
    return answered.json()


def _goes_along(root: Path, owner: str) -> list[tuple[object, object, object]]:
    return [
        (one["connection_type"], one["target_entity"], one.get("description"))
        for one in owned_relations(root).get(owner, [])
    ]


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_a_relation_to_an_enterprise_artifact_goes_along_to_the_enterprise_entity(
    relations_workspace, strategy: str,
) -> None:
    client, engagement, enterprise, repo = relations_workspace
    _held_by_the_enterprise(enterprise, repo)

    done = _resolve(client, strategy)

    assert done["executed"] is True, done
    assert _goes_along(enterprise, HELD) == [(ASSOCIATION, ENT_ENTITY_ID, "Goes along.")]
    assert PROMOTED not in owned_relations(enterprise), "no relations file is written under the engagement's id"
    assert not list(enterprise.rglob(f"{PROMOTED}*")), "the enterprise holds the entity under its own id only"
    assert PROMOTED not in owned_relations(engagement)


@pytest.mark.parametrize("strategy", STRATEGIES)
def test_the_reference_names_the_enterprise_entity_and_records_what_did_not_go_along(
    relations_workspace, strategy: str,
) -> None:
    client, engagement, enterprise, repo = relations_workspace
    _held_by_the_enterprise(enterprise, repo)

    done = _resolve(client, strategy)

    assert done["executed"] is True, done
    assert reference_to(engagement, PROMOTED) is None, "the engagement's id names nothing the enterprise holds"
    reference = reference_to(engagement, HELD)
    assert reference is not None
    now = owned_relations(engagement)
    assert [one["target_entity"] for one in now[POINTS_AT_PROMOTED]] == [reference.artifact_id]
    assert [one["connection_type"] for one in now[SYMMETRIC_END]] == [ASSOCIATION]
    assert [one["connection_type"] for one in now[DOWNGRADED_END]] == [ASSOCIATION]
    provenance = promotion_provenance(reference.extra)
    assert provenance is not None
    assert {(one.outcome, one.connection_type, one.target) for one in provenance.relations} == {
        ("rehome", ASSOCIATION, SYMMETRIC_END), ("downgrade", INFLUENCE, DOWNGRADED_END),
        ("leave_behind", AGGREGATION, LEFT_BEHIND_END),
    }


@pytest.mark.parametrize(("strategy", "kept"), [
    ("accept_enterprise", "As the enterprise states it."),
    ("merge", "As the enterprise states it."),
    ("accept_engagement", "Goes along."),
])
def test_a_relation_both_state_is_kept_once_and_the_one_not_kept_is_named(
    relations_workspace, strategy: str, kept: str,
) -> None:
    client, _engagement, enterprise, repo = relations_workspace
    _held_by_the_enterprise(enterprise, repo, [
        {"connection_type": ASSOCIATION, "target_entity": ENT_ENTITY_ID, "description": "As the enterprise states it."},
    ])

    done = _resolve(client, strategy)

    assert done["executed"] is True, done
    assert _goes_along(enterprise, HELD) == [(ASSOCIATION, ENT_ENTITY_ID, kept)]
    named = [one for one in done["warnings"] if ENT_ENTITY_ID in one and ASSOCIATION in one]
    assert len(named) == 1, done["warnings"]


def test_a_relation_of_an_entity_promoted_alongside_names_the_enterprise_entity(relations_workspace) -> None:
    client, engagement, enterprise, repo = relations_workspace
    _held_by_the_enterprise(enterprise, repo)
    write_entity(engagement, ADDED_ALONGSIDE, "Requirement Promoted Alongside")
    write_relations(engagement, ADDED_ALONGSIDE, [
        {"connection_type": INFLUENCE, "target_entity": PROMOTED, "description": "Shapes the one held."},
    ])
    repo.refresh()

    done = _resolve(client, "accept_enterprise", entity_ids=(PROMOTED, ADDED_ALONGSIDE))

    assert done["executed"] is True, done
    assert _goes_along(enterprise, ADDED_ALONGSIDE) == [(INFLUENCE, HELD, "Shapes the one held.")]
