"""A rejected promotion is taken back into the engagement, and the engagement reads as it did before. [B214]

Promote, submit, have a reviewer reject, take back: the artifact lies where it lay, every relation the
engagement stated is stated again by the entity that owned it, the reference is gone and both trees verify.
Held for each outcome a relation that could not go along may have had, and for a reference that records
nothing, whose promotion is read from the engagement's history instead.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.enterprise_reference import PROMOTED_FROM
from src.application.modeling.promotion_provenance import promotion_provenance
from src.domain.artifact_id import connection_id
from src.infrastructure.enterprise_review.change_notice_store import shown_notices
from src.infrastructure.enterprise_review.review_accept import ChosenChange
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import read_reviews
from src.infrastructure.write.artifact_write._promote_file_ops import rewrite_promoted_frontmatter
from src.infrastructure.write.artifact_write.promotion_take_back import take_back_promotions
from src.infrastructure.write.artifact_write.relation_carry import CarriedRelation, carry_relations
from src.infrastructure.write.artifact_write.verify import collect_verification_errors
from tests.support.change_submission_fixtures import reviewer_clone
from tests.support.git_workflow_fixtures import git, write_entity
from tests.support.promotion_relation_fixtures import (
    DIRECTED,
    LEFT_BEHIND_END,
    OTHER_DIRECTED,
    PROMOTED,
    SYMMETRIC,
    owned_relations,
    reference_to,
)

_ENTITY = Path("model/motivation/requirement") / f"{PROMOTED}.md"


def _as_a_promotion_wrote_it_before_anything_was_recorded(engagement: Path) -> None:
    """Leave the engagement as a promotion left it when a relation that could not go along was dropped: no
    record on the reference, and nothing standing for the relations."""
    reference = reference_to(engagement, PROMOTED)
    recorded = promotion_provenance(reference.extra)
    for original in recorded.relations:
        stood_in = original.stand_in or original.connection_type
        if original.outcome == "leave_behind":
            continue
        owner = engagement / _ENTITY.parent / f"{original.target}.outgoing.md"
        carry_relations(owner, source_entity=original.target, carried=[
            CarriedRelation(connection_id(original.target, reference.artifact_id, stood_in), None),
        ])
    rewrite_promoted_frontmatter(
        reference.path, lambda fields: {k: v for k, v in fields.items() if k != PROMOTED_FROM},
    )


def _promote_and_have_it_rejected(
    workspace, tmp_path: Path, stated: dict[str, str], *, forget: bool = False, also: tuple[str, ...] = (),
):
    """Promote `PROMOTED` (and `also`), submit it, have a reviewer reject all of it, and answer the notice."""
    client, engagement, enterprise, repo = workspace
    done = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED, *also], "relation_outcomes": stated, "dry_run": False,
    }).json()
    assert done["executed"], done
    if forget:
        _as_a_promotion_wrote_it_before_anything_was_recorded(engagement)
    git(engagement, "add", "-A")
    git(engagement, "commit", "-q", "-m", "promote a requirement")
    assert client.post("/api/sync/enterprise/save", json={"message": "promote"}).status_code == 200
    assert client.post("/api/sync/enterprise/submit").status_code == 200
    reviewer = reviewer_clone(enterprise, tmp_path)
    (review,) = read_reviews(reviewer)
    reject_changes(
        reviewer, review.review_id,
        [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()], reason="No.",
    )
    git(enterprise, "fetch", "-q", "--prune", "origin")
    repo.refresh()
    (notice,) = shown_notices(repo, None)
    return notice


@pytest.mark.verifies("REQ@1796829054.ssictCM")
@pytest.mark.parametrize(
    ("stated", "forget"),
    [
        pytest.param({DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"}, False, id="one-of-each-outcome"),
        pytest.param({DIRECTED: "leave_behind", OTHER_DIRECTED: "leave_behind"}, False, id="left-behind"),
        pytest.param({DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"}, True, id="read-from-history"),
    ],
)
def test_taking_back_leaves_the_engagement_as_it_was_before_the_promotion(
    relations_workspace, tmp_path: Path, stated: dict[str, str], forget: bool,
) -> None:
    _client, engagement, enterprise, repo = relations_workspace
    relations_before = owned_relations(engagement)
    entity_before = (engagement / _ENTITY).read_text(encoding="utf-8")
    notice = _promote_and_have_it_rejected(relations_workspace, tmp_path, stated, forget=forget)
    assert owned_relations(engagement) != relations_before, "the promotion changed who states what"

    report = take_back_promotions(repo, notice, dry_run=False)

    assert report.executed, report
    (taken,) = report.taken_back
    assert (taken.restored_to, taken.origin) == (_ENTITY.as_posix(), "history" if forget else "recorded")
    assert taken.not_restored == []
    assert owned_relations(engagement) == relations_before
    assert (engagement / _ENTITY).read_text(encoding="utf-8") == entity_before
    assert reference_to(engagement, PROMOTED) is None
    assert not taken.removed_from_enterprise_checkout, "the checkout left the rejected branch for main"
    assert not (enterprise / _ENTITY).exists()
    assert collect_verification_errors(engagement, include_diagrams=True) == []
    assert collect_verification_errors(enterprise, include_diagrams=True) == []


def test_each_outcome_is_undone_by_name(relations_workspace, tmp_path: Path) -> None:
    _client, _engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )

    (taken,) = take_back_promotions(repo, notice, dry_run=False).taken_back

    assert {SYMMETRIC, DIRECTED, OTHER_DIRECTED} <= set(taken.relations_restored)
    assert len(taken.stand_ins_removed) == 2, "the re-homed relation and the association that stood for another"


def test_every_relation_the_restored_entity_states_is_counted_as_restored(relations_workspace, tmp_path: Path) -> None:
    """Owner walk 3: "Activity Diagram" and its relation were rejected together, and the take-back said "0
    relations restored" while the relation was back. A relation that went along comes back from the rejected
    branch's own relations file, and that path named none of what it restored."""
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )

    (taken,) = take_back_promotions(repo, notice, dry_run=False).taken_back

    stated = {
        connection_id(PROMOTED, str(one["target_entity"]), str(one["connection_type"]))
        for one in owned_relations(engagement)[PROMOTED]
    }
    assert set(taken.relations_restored) == stated, "each relation it states again is named, once"
    assert len(taken.relations_restored) == len(stated)


def test_a_dry_run_says_what_would_happen_and_changes_nothing(relations_workspace, tmp_path: Path) -> None:
    _client, engagement, enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )
    promoted = owned_relations(engagement)
    status = git(engagement, "status", "--short"), git(enterprise, "status", "--short")

    report = take_back_promotions(repo, notice, dry_run=True)

    assert not report.executed and report.verification_errors == []
    assert [one.artifact_id for one in report.taken_back] == [PROMOTED]
    assert owned_relations(engagement) == promoted
    assert (git(engagement, "status", "--short"), git(enterprise, "status", "--short")) == status
    assert reference_to(engagement, PROMOTED) is not None


def test_taking_back_twice_does_nothing_the_second_time(relations_workspace, tmp_path: Path) -> None:
    _client, _engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )
    take_back_promotions(repo, notice, dry_run=False)

    again = take_back_promotions(repo, notice, dry_run=False)

    assert again.taken_back == [] and not again.executed
    assert [one["artifact_id"] for one in again.skipped] == [PROMOTED]


def test_rest_and_mcp_take_back_the_same_way_and_ask_before_they_write(relations_workspace, tmp_path: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, _repo = relations_workspace
    before = owned_relations(engagement)
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )
    address = f"/api/change-notices/{notice.notice_id}/take-back"

    asked = client.post(address, json={})
    by_tool = mcp.artifact_take_back_promotions(
        notice.notice_id, repo_root=str(engagement), enterprise_root=str(enterprise),
    )

    assert asked.status_code == 200, asked.text
    assert asked.json() == by_tool, "one answer on both surfaces"
    assert (asked.json()["dry_run"], asked.json()["executed"]) == (True, False), "stating nothing changes nothing"
    assert reference_to(engagement, PROMOTED) is not None

    done = client.post(address, json={"dry_run": False}).json()

    assert done["executed"] and [one["artifact_id"] for one in done["taken_back"]] == [PROMOTED]
    assert owned_relations(engagement) == before
    assert client.post("/api/change-notices/no-such-notice/take-back", json={}).status_code == 404
    unknown = mcp.artifact_take_back_promotions("no-such-notice", repo_root=str(engagement))
    assert unknown["error"]["code"] == "not_found"


def _shown(client) -> list[str]:
    return [one["notice_id"] for one in client.get("/api/change-notices").json()["items"]]


def test_a_notice_goes_with_the_take_back_that_leaves_nothing_on_it(relations_workspace, tmp_path: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, _repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )
    address = f"/api/change-notices/{notice.notice_id}/take-back"

    asked = client.post(address, json={}).json()

    assert asked["notice_dismissed"] is True, "a dry run says the notice would go"
    assert _shown(client) == [notice.notice_id], "and leaves it shown"

    done = client.post(address, json={"dry_run": False}).json()

    assert done["executed"] and done["notice_dismissed"] is True
    assert _shown(client) == []
    again = mcp.artifact_take_back_promotions(
        notice.notice_id, repo_root=str(engagement), enterprise_root=str(enterprise),
    )
    assert again["error"]["code"] == "conflict", "the rejection is held, with nothing left on it to take back"


def test_a_notice_stays_while_something_it_names_is_not_taken_back(relations_workspace, tmp_path: Path) -> None:
    from src.infrastructure.mcp import mcp_artifact_server as mcp

    client, engagement, enterprise, _repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade"}, also=(LEFT_BEHIND_END,),
    )
    write_entity(engagement, LEFT_BEHIND_END, "Written Again Meanwhile")

    done = mcp.artifact_take_back_promotions(
        notice.notice_id, dry_run=False, repo_root=str(engagement), enterprise_root=str(enterprise),
    )

    assert done["executed"], done
    assert [one["artifact_id"] for one in done["taken_back"]] == [PROMOTED]
    assert [one["artifact_id"] for one in done["skipped"]] == [LEFT_BEHIND_END]
    assert done["notice_dismissed"] is False
    assert _shown(client) == [notice.notice_id]


def test_a_take_back_leaves_the_enterprise_checkout_clean_on_main(relations_workspace, tmp_path: Path) -> None:
    """Owner walk 3: right after a take-back the branch panel said "Manual recovery needed" until the next poll.
    The rejection had closed the review, and the take-back removed the artifact from the checkout while it still
    stood on the rejected branch: a submitted branch with unsaved edits. The checkout leaves a review the
    rejection closed first, as the poll leaves it, and nothing is then removed from a branch under review."""
    from src.infrastructure.git import enterprise_sync_state
    from src.infrastructure.git.git_repository_state import current_branch, has_uncommitted_changes

    client, _engagement, enterprise, _repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )
    submitted = enterprise_sync_state.load(enterprise)
    assert submitted.is_pending() and current_branch(enterprise) == submitted.branch, "the poll has not run"

    done = client.post(f"/api/change-notices/{notice.notice_id}/take-back", json={"dry_run": False}).json()

    assert done["executed"], done
    assert current_branch(enterprise) == "main"
    assert not has_uncommitted_changes(enterprise), git(enterprise, "status", "--short")
    assert enterprise_sync_state.load(enterprise).is_synced()
    assert submitted.branch not in git(enterprise, "branch", "--list")
    assert not (enterprise / _ENTITY).exists()


def test_a_dry_run_says_nothing_is_removed_from_a_checkout_that_will_leave_the_branch(
    relations_workspace, tmp_path: Path,
) -> None:
    """The dry run answers what the act does: the checkout returns to `main`, which never held the artifact."""
    _client, _engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(
        relations_workspace, tmp_path, {DIRECTED: "downgrade", OTHER_DIRECTED: "leave_behind"},
    )

    (asked,) = take_back_promotions(repo, notice, dry_run=True).taken_back
    (done,) = take_back_promotions(repo, notice, dry_run=False).taken_back

    assert asked.removed_from_enterprise_checkout is done.removed_from_enterprise_checkout is False
