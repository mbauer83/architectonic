"""A reviewer accepts part of a set promoted together: what becomes of a relation between an accepted entity
and a rejected one. [B192, item 7]

The review's unit of decision is one change — an entity, a document, a diagram, or one relation — and the
review graph refuses a relation whose end is rejected (`needs_rejected`). So the enterprise never holds a
relation to an entity it does not hold. The relation's own statement, though, was the engagement's: taken
back, the rejected entity comes home, while the accepted entity is a reference in the engagement, which
cannot own a directed relation, and `main` holds it without the relation. This test states the exact case;
what the review should do is the owner's decision, so it is held as an expected failure meanwhile.
"""

from __future__ import annotations

import pytest

from src.application.modeling.review_units import ChangeKey
from src.infrastructure.enterprise_review.change_notice_store import shown_notices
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


@pytest.mark.xfail(strict=True, reason="a relation split from its accepted owner is lost; owner decision (B192 item 7)")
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
    accepted = accept_changes(
        reviewer, review.review_id, [ChosenChange(entity, units[entity].digest)],
        include_needed=False, note="Only the first.", dry_run=False,
    )
    assert accepted is not None
    (review,) = read_reviews(reviewer)
    reject_changes(
        reviewer, review.review_id,
        [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()], reason="Not these.",
    )
    git(enterprise, "fetch", "-q", "--prune", "origin")
    git(enterprise, "checkout", "-q", "main")
    git(enterprise, "pull", "-q", "--ff-only", "origin", "main")
    repo.refresh()
    (notice,) = shown_notices(repo, None)
    rejected = {change.key.artifact_id: change.key.kind for change, _ in notice.rejected}
    relation = next(key for key, kind in rejected.items() if kind == "relation" and key.endswith(_AGGREGATION))
    assert rejected.get(LEFT_BEHIND_END) == "entity", rejected

    report = take_back_promotions(repo, notice, dry_run=False)

    assert report.executed, report
    stated_in_engagement = [
        one for many in owned_relations(engagement).values() for one in many
        if one["target_entity"] == LEFT_BEHIND_END and str(one["connection_type"]).endswith("aggregation")
    ]
    stated_on_main = [one for many in owned_relations(enterprise).values() for one in many
                      if one["target_entity"] == LEFT_BEHIND_END]
    named = [one for one in report.skipped if one["artifact_id"] == relation]
    assert stated_in_engagement or stated_on_main or named, (
        "the relation the engagement stated is stated nowhere and the take-back does not name it"
    )
