"""Rejecting a review's remainder records the reason and closes the branch. [B162 slice 5]

A rejection covers exactly what is open, as the reviewer saw it, and needs a reason. Nothing reaches `main`.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.review_refusal import ReviewRefused
from src.application.modeling.review_units import ChangeKey
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.enterprise_review.review_accept import ChosenChange, accept_changes
from src.infrastructure.enterprise_review.review_reject import reject_changes
from src.infrastructure.enterprise_review.reviews import NoSuchReview, read_review
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git, valid_entity_md
from tests.support.review_branch_fixtures import (
    ADDED_A,
    ADDED_B,
    BRANCH,
    REVIEW_ID,
    commit_on_main,
    entity_file,
    entity_path,
    fresh_clone,
    push_review_branch,
    refetch,
    relations_file,
)


@pytest.fixture
def remote(submission_workspace, tmp_path: Path) -> tuple[Path, Path, Path]:
    _engagement, enterprise, _repo = submission_workspace
    return (
        fresh_clone(enterprise, tmp_path / "proposer"), fresh_clone(enterprise, tmp_path / "reviewer"),
        enterprise,
    )


def _open(reviewer: Path) -> list[ChosenChange]:
    refetch(reviewer)
    review = read_review(reviewer, REVIEW_ID)
    return [ChosenChange(key, review.graph.units[key].digest) for key in review.graph.open_keys()]


def test_a_partial_accept_then_reject_the_rest_closes_the_branch(remote) -> None:
    proposer, reviewer, enterprise = remote
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), entity_file(ADDED_B, "Added Beta"),
        relations_file(ENT_ENTITY_ID, ADDED_A),
    ]))
    first = [one for one in _open(reviewer) if one.key.artifact_id == ADDED_B]
    accept_changes(reviewer, REVIEW_ID, first, include_needed=False, note="", dry_run=False)
    main_before = git(enterprise, "ls-remote", "origin", "main")

    outcome = reject_changes(reviewer, REVIEW_ID, _open(reviewer), reason="  Remodelled elsewhere.  ")

    assert outcome.closed and {unit.key.artifact_id for unit in outcome.rejected} == {
        ADDED_A, next(k.artifact_id for k in (u.key for u in outcome.rejected) if k.kind == "relation"),
    }
    assert git(enterprise, "ls-remote", "origin", BRANCH) == ""
    assert git(enterprise, "ls-remote", "origin", "main") == main_before, "a rejection puts nothing on main"
    accepted, rejected = recorded_decisions(reviewer)
    assert (accepted.verdict, rejected.verdict, rejected.reason) == ("accept", "reject", "Remodelled elsewhere.")


def test_a_rejection_needs_a_reason(remote) -> None:
    proposer, reviewer, _enterprise = remote
    push_review_branch(proposer, dict([entity_file(ADDED_B, "Added Beta")]))

    with pytest.raises(ReviewRefused) as refused:
        reject_changes(reviewer, REVIEW_ID, _open(reviewer), reason=" \n ")

    assert refused.value.code == "reason_required"
    assert recorded_decisions(reviewer) == ()


def test_a_remainder_that_is_not_what_is_open_is_refused(remote) -> None:
    proposer, reviewer, _enterprise = remote
    push_review_branch(proposer, dict([entity_file(ADDED_B, "Added Beta")]))
    seen = _open(reviewer)
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Pushed Meanwhile")]))

    with pytest.raises(ReviewRefused) as refused:
        reject_changes(reviewer, REVIEW_ID, seen, reason="No.")

    assert refused.value.code == "remainder_mismatch"
    assert [c.key for c in refused.value.concerns] == [ChangeKey("entity", ADDED_A)]


def test_a_change_main_moved_under_is_part_of_the_remainder(remote) -> None:
    proposer, reviewer, _enterprise = remote
    push_review_branch(proposer, {entity_path(ENT_ENTITY_ID): valid_entity_md(ENT_ENTITY_ID, "Renamed")})
    commit_on_main(reviewer, {entity_path(ENT_ENTITY_ID): valid_entity_md(ENT_ENTITY_ID, "Renamed On Main")})

    outcome = reject_changes(reviewer, REVIEW_ID, _open(reviewer), reason="Main moved on.")

    assert [unit.standing for unit in outcome.rejected] == ["moved_upstream"] and outcome.closed


def test_a_change_pushed_after_a_rejection_that_needs_a_rejected_one_cannot_be_accepted(remote) -> None:
    proposer, reviewer, _enterprise = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha"), entity_file(ADDED_B, "Added Beta")]))
    accept_changes(reviewer, REVIEW_ID, [o for o in _open(reviewer) if o.key.artifact_id == ADDED_B],
                   include_needed=False, note="", dry_run=False)
    remainder = _open(reviewer)
    push_review_branch(proposer, dict([relations_file(ENT_ENTITY_ID, ADDED_A)]))
    refetch(reviewer)
    review = read_review(reviewer, REVIEW_ID)
    relation = next(key for key in review.graph.open_keys() if key.kind == "relation")
    reject_changes(reviewer, REVIEW_ID, [*remainder, ChosenChange(relation, review.graph.units[relation].digest)],
                   reason="Not now.")
    push_review_branch(proposer, dict([relations_file(ADDED_B, ADDED_A)]))

    refetch(reviewer)
    review = read_review(reviewer, REVIEW_ID)
    (pushed_later,) = (u for u in review.units if u.standing == "open")

    assert pushed_later.key.artifact_id.startswith("REQ@1000000702")
    assert review.graph.blocked_by(pushed_later.key) == "needs Added Alpha, which cannot be accepted"


def test_a_review_decided_to_the_end_is_still_read_by_its_decisions(remote) -> None:
    """The branch is gone at the last decision; the review reads from its records, every change with how it
    was decided, and nothing on it can be decided again."""
    proposer, reviewer, _enterprise = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha"), entity_file(ADDED_B, "Added Beta")]))
    accept_changes(reviewer, REVIEW_ID, [o for o in _open(reviewer) if o.key.artifact_id == ADDED_B],
                   include_needed=False, note="", dry_run=False)
    assert reject_changes(reviewer, REVIEW_ID, _open(reviewer), reason="Not now.").closed

    review = read_review(reviewer, REVIEW_ID)

    assert {(u.key.artifact_id, u.status, u.standing) for u in review.units} == {
        (ADDED_A, "added", "rejected"), (ADDED_B, "added", "accepted"),
    }
    assert [record.verdict for record in review.decisions] == ["accept", "reject"]
    assert not review.has_open() and review.origin.engagement == "ENG-PAYMENTS"
    with pytest.raises(ReviewRefused) as refused:
        reject_changes(reviewer, REVIEW_ID, [], reason="Again.")
    assert refused.value.code == "not_open"
    assert len(recorded_decisions(reviewer)) == 2


def test_a_review_nobody_decided_and_whose_branch_is_gone_is_not_read(remote) -> None:
    _proposer, reviewer, _enterprise = remote

    with pytest.raises(NoSuchReview):
        read_review(reviewer, REVIEW_ID)
