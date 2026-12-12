"""A reviewer accepts part of a set promoted together: what becomes of a relation between an accepted entity
and a rejected one. [B192, item 7]

The review refuses a relation whose end is rejected (`needs_rejected`), so the enterprise never holds a relation
to an entity it does not hold. And an entity is decided with the relations it owns: accepting the owner while
its relation is left out is refused naming the relation (`relation_split`). The reviewer may accept the owner
and drop the relation explicitly; it is then rejected in the same act, and the take-back, which restores the
rejected entity but cannot give the engagement's reference to the accepted owner a directed relation, names it.
"""

from __future__ import annotations

import pytest

from src.application.modeling.review_refusal import ReviewRefused
from src.application.modeling.review_units import ChangeKey
from src.infrastructure.enterprise_review.change_notice_store import shown_notices
from src.infrastructure.enterprise_review.decision_rows import accept_row
from src.infrastructure.enterprise_review.review_accept import ChosenChange, accept_changes
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import read_reviews
from src.infrastructure.write.artifact_write.promotion_take_back import take_back_promotions
from tests.support.change_submission_fixtures import reviewer_clone
from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import (
    DIRECTED,
    LEFT_BEHIND_END,
    PROMOTED,
    owned_relations,
)

#: How the review names the aggregation `PROMOTED` owns to `LEFT_BEHIND_END`: by short ids.
_AGGREGATION = "PrmZ@@archimate-aggregation"


def test_the_relation_between_an_accepted_and_a_rejected_entity_is_stated_nowhere(relations_workspace, tmp_path):
    client, engagement, enterprise, repo = relations_workspace
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED, LEFT_BEHIND_END], "relation_outcomes": {DIRECTED: "downgrade"}, "dry_run": False,
    }).json()
    assert done["executed"], done
    git(engagement, "add", "-A")
    git(engagement, "commit", "-q", "-m", "promote two requirements and the relation between them")
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200
    assert client.post("/api/sync/enterprise/submit").status_code == 200
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    units = review.graph.units
    entity = ChangeKey("entity", PROMOTED)
    assert entity in units, sorted(units)
    split = next(key for key in units if key.kind == "relation" and key.artifact_id.endswith(_AGGREGATION))
    with pytest.raises(ReviewRefused) as refused:
        accept_changes(
            reviewer, review.review_id, [ChosenChange(entity, units[entity].digest)],
            include_needed=False, note="Only the first.", dry_run=False,
        )
    assert refused.value.code == "relation_split", refused.value.concerns
    assert split in {concern.key for concern in refused.value.concerns}
    left_out = sorted(concern.key for concern in refused.value.concerns if concern.key is not None)
    accepted = accept_changes(
        reviewer, review.review_id, [ChosenChange(entity, units[entity].digest)],
        include_needed=False, note="Only the first.", dry_run=False,
        drop=[ChosenChange(key, units[key].digest) for key in left_out],
    )
    assert accepted is not None
    assert [unit.key for unit in accepted.dropped] == left_out
    (review,) = read_reviews(reviewer)
    reject_changes(
        reviewer, review.review_id,
        [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()], reason="Not these.",
    )
    git(enterprise, "fetch", "-q", "--prune", "origin")
    git(enterprise, "checkout", "-q", "main")
    git(enterprise, "pull", "-q", "--ff-only", "origin", "main")
    repo.refresh()
    notices = shown_notices(repo, None)
    rejected = {change.key.artifact_id: change.key.kind for notice in notices for change, _ in notice.rejected}
    relation = next(key for key, kind in rejected.items() if kind == "relation" and key.endswith(_AGGREGATION))
    assert rejected.get(LEFT_BEHIND_END) == "entity", rejected

    reports = [take_back_promotions(repo, notice, dry_run=False) for notice in notices]

    report = next(report for report in reports if report.taken_back)
    assert report.executed, report
    stated_in_engagement = [
        one for many in owned_relations(engagement).values() for one in many
        if one["target_entity"] == LEFT_BEHIND_END and str(one["connection_type"]).endswith("aggregation")
    ]
    stated_on_main = [one for many in owned_relations(enterprise).values() for one in many
                      if one["target_entity"] == LEFT_BEHIND_END]
    named = [one for each in reports for one in each.skipped if one["artifact_id"] == relation]
    assert stated_in_engagement or stated_on_main or named, (
        "the relation the engagement stated is stated nowhere and the take-back does not name it"
    )


def test_a_dropped_relation_is_named_in_the_answer_and_in_the_proposers_notice(relations_workspace, tmp_path):
    client, engagement, enterprise, repo = relations_workspace
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED, LEFT_BEHIND_END], "relation_outcomes": {DIRECTED: "downgrade"}, "dry_run": False,
    }).json()
    assert done["executed"], done
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200
    assert client.post("/api/sync/enterprise/submit").status_code == 200
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    units = review.graph.units
    entity = ChangeKey("entity", PROMOTED)
    owned = sorted(review.graph.owned_relations(entity))

    accepted = accept_changes(
        reviewer, review.review_id, [ChosenChange(entity, units[entity].digest)],
        include_needed=False, note="", dry_run=False, drop=[ChosenChange(key, units[key].digest) for key in owned],
    )
    row = accept_row(accepted)

    assert [one["artifact_id"] for one in row["dropped"]] == [key.artifact_id for key in owned]  # type: ignore[union-attr]
    assert row["dropped_decision_id"]
    git(enterprise, "fetch", "-q", "--prune", "origin")
    repo.refresh()
    dropping = next(notice for notice in shown_notices(repo, None)
                    if notice.notice_id == row["dropped_decision_id"])
    assert dropping.decision.reason.startswith("Dropped when Promoted Requirement was accepted")
    assert sorted(change.key for change, _ in dropping.rejected) == owned


def test_the_mcp_accept_passes_the_relations_dropped_explicitly(monkeypatch, tmp_path) -> None:
    from src.infrastructure.mcp.artifact_mcp import review_tools

    seen: dict[str, object] = {}

    def accepting(root, review_id, chosen, **options):  # noqa: ANN001, ANN003, ANN202
        seen.update(options)
        raise ReviewRefused("not_open", "stop here")

    monkeypatch.setattr(review_tools, "_authority", lambda: tmp_path)
    monkeypatch.setattr(review_tools, "accept_changes", accepting)
    review_tools.artifact_accept_changes(
        "r", [{"kind": "entity", "artifact_id": PROMOTED, "digest": "d"}],
        drop_relations=[{"kind": "relation", "artifact_id": f"{PROMOTED}---{LEFT_BEHIND_END}@@x", "digest": "e"}],
    )

    assert [one.key.artifact_id for one in seen["drop"]] == [f"{PROMOTED}---{LEFT_BEHIND_END}@@x"]  # type: ignore[attr-defined]
