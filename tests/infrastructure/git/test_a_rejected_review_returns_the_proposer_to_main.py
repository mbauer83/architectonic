"""A review closed by a rejection returns the proposing deployment's enterprise checkout to `main`. [0.14.0 u27]

Old behaviour: the proposing deployment waited on its submitted working branch until `main` carried all of it.
A review whose rest was rejected never does, so the checkout stayed on the dead branch as *Awaiting review* for
good; taking the rejected promotion back then removed its file from that branch's working tree, and the status
read *Manual recovery needed*. A rejection decides everything still open on the review, so a rejection recorded
against the tip this deployment submitted means nothing is left in front of anybody: what was accepted is on
`main`, and what was rejected is a notice the engagement takes back from the decided tip.
"""

from __future__ import annotations

import asyncio
from pathlib import Path

from src.application.modeling.review_units import ChangeKey, DecidedChange, DecisionRecord
from src.infrastructure.enterprise_review.decision_records import record_decision
from src.infrastructure.enterprise_review.reviews import review_id_of
from src.infrastructure.git import enterprise_sync_state
from src.infrastructure.git.enterprise_branch_lifecycle import (
    ensure_working_branch,
    leave_a_review_the_rejection_closed,
    push_enterprise_branch,
)
from src.infrastructure.git.git_sync import GitSyncManager
from src.infrastructure.git.git_sync_enterprise import sync_enterprise
from src.infrastructure.git.git_work_commits import commit_enterprise_work
from tests.support.git_workflow_fixtures import build_workflow_pair, git, write_entity

REJECTED = "REQ@1000001301.RjEnt.rejected-requirement"


def _submitted(tmp_path: Path) -> tuple[Path, enterprise_sync_state.EnterpriseSyncState]:
    _, enterprise = build_workflow_pair(tmp_path)
    ensure_working_branch(enterprise)
    write_entity(enterprise, REJECTED, "Rejected Requirement")
    commit_enterprise_work(enterprise, "Promote a requirement")
    push_enterprise_branch(enterprise)
    state = enterprise_sync_state.load(enterprise)
    assert state.is_pending() and state.branch and state.branch_tip
    return enterprise, state


def _decided(enterprise: Path, state: enterprise_sync_state.EnterpriseSyncState, verdict: str, tip: str) -> None:
    assert state.branch is not None
    record_decision(enterprise, DecisionRecord(
        decision_id="20261214T090000Z-0001", review_id=review_id_of(state.branch), tip=tip,
        engagement="ENG-TEST", verdict=verdict,  # type: ignore[arg-type]
        decided_by="mia", decided_at="2026-12-14T09:00:00.000Z",
        changes=(DecidedChange(ChangeKey("entity", REJECTED), "0" * 16, "Rejected Requirement", "added"),),
        reason="Not for the enterprise." if verdict == "reject" else "",
    ))


def _poll(enterprise: Path) -> None:
    asyncio.run(sync_enterprise(GitSyncManager([]), enterprise))


def test_a_rejection_of_the_submitted_tip_returns_the_checkout_to_main(tmp_path: Path) -> None:
    enterprise, state = _submitted(tmp_path)
    assert state.branch_tip is not None
    _decided(enterprise, state, "reject", state.branch_tip)

    _poll(enterprise)

    assert enterprise_sync_state.load(enterprise).is_synced()
    assert git(enterprise, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert git(enterprise, "branch", "--list", state.branch or "").strip() == ""


def test_a_rejection_after_a_take_back_emptied_the_tree_still_returns_it(tmp_path: Path) -> None:
    """The order the engagement may act in: the rejected file already left the working tree before the poll."""
    enterprise, state = _submitted(tmp_path)
    assert state.branch_tip is not None
    _decided(enterprise, state, "reject", state.branch_tip)
    for held in enterprise.rglob(f"{REJECTED}*.md"):
        held.unlink()

    _poll(enterprise)

    assert enterprise_sync_state.load(enterprise).is_synced()
    assert git(enterprise, "status", "--porcelain", "--", "model").strip() == ""


def test_a_rejection_of_an_earlier_tip_leaves_a_resubmission_waiting(tmp_path: Path) -> None:
    enterprise, state = _submitted(tmp_path)
    _decided(enterprise, state, "reject", "f" * 40)

    _poll(enterprise)

    assert enterprise_sync_state.load(enterprise).is_pending()


def test_an_acceptance_alone_does_not_close_the_review(tmp_path: Path) -> None:
    """An accept may leave changes open; only `main` carrying the content, or a rejection of the rest, closes it."""
    enterprise, state = _submitted(tmp_path)
    assert state.branch_tip is not None
    _decided(enterprise, state, "accept", state.branch_tip)

    _poll(enterprise)

    assert enterprise_sync_state.load(enterprise).is_pending()


def test_recording_the_first_decision_leaves_no_branch_behind(tmp_path: Path) -> None:
    """Old behaviour: the decisions branch's first commit was made on an orphan branch in a worktree, and the
    branch stayed in the clone (`arch-decisions-<hex>`) after the worktree went."""
    enterprise, state = _submitted(tmp_path)
    assert state.branch_tip is not None

    _decided(enterprise, state, "reject", state.branch_tip)

    assert git(enterprise, "branch", "--list", "arch-decisions-*").strip() == ""


def test_an_act_leaves_a_review_the_rejection_closed_as_the_poll_does(tmp_path: Path) -> None:
    """Taking the rejected work back does not wait for the poll: it leaves the branch through the same transition."""
    enterprise, state = _submitted(tmp_path)
    assert state.branch_tip is not None
    _decided(enterprise, state, "reject", state.branch_tip)

    assert leave_a_review_the_rejection_closed(enterprise) is True

    assert enterprise_sync_state.load(enterprise).is_synced()
    assert git(enterprise, "rev-parse", "--abbrev-ref", "HEAD").strip() == "main"
    assert git(enterprise, "branch", "--list", state.branch or "").strip() == ""
    assert leave_a_review_the_rejection_closed(enterprise) is False, "and a second time finds nothing to leave"


def test_an_act_leaves_a_review_still_open_where_it_is(tmp_path: Path) -> None:
    enterprise, state = _submitted(tmp_path)
    _decided(enterprise, state, "reject", "f" * 40)

    assert leave_a_review_the_rejection_closed(enterprise) is False

    assert enterprise_sync_state.load(enterprise).is_pending()
    assert git(enterprise, "rev-parse", "--abbrev-ref", "HEAD").strip() == state.branch
