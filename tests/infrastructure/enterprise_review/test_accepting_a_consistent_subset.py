"""Accepting a consistent subset of a review puts one commit on `main` and records the decision. [B162 slice 4]

Real repositories and a bare remote. The proposer pushes a working branch; the reviewer's clone accepts from
it. What reaches `main` is checked on the remote itself, through a third clone.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.review_refusal import ReviewRefused
from src.application.modeling.review_units import ChangeKey
from src.domain.repository.repo_scope import infer_repo_scope
from src.infrastructure.enterprise_review.accept_tree import ENTERPRISE_LEAF
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.enterprise_review.review_accept import AcceptTree, ChosenChange, accept_changes
from src.infrastructure.enterprise_review.reviews import read_review
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git
from tests.support.review_branch_fixtures import (
    ADDED_A,
    ADDED_B,
    BRANCH,
    REVIEW_ID,
    commit_on_main,
    entity_file,
    entity_path,
    fresh_clone,
    outgoing_path,
    push_review_branch,
    refetch,
    relations_file,
)

OTHER = "REQ@1000000605.WfTwo.a-second-enterprise-requirement"


@pytest.fixture
def remote(submission_workspace, tmp_path: Path) -> tuple[Path, Path, Path]:
    _engagement, enterprise, _repo = submission_workspace
    return (
        fresh_clone(enterprise, tmp_path / "proposer"), fresh_clone(enterprise, tmp_path / "reviewer"),
        enterprise,
    )


def _chosen(reviewer: Path, *artifact_ids: str) -> list[ChosenChange]:
    refetch(reviewer)
    review = read_review(reviewer, REVIEW_ID)
    return [ChosenChange(unit.key, unit.digest) for unit in review.units if unit.key.artifact_id in artifact_ids]


def _relation_id(reviewer: Path) -> str:
    refetch(reviewer)
    return next(u.key.artifact_id for u in read_review(reviewer, REVIEW_ID).units if u.key.kind == "relation")


def _on_main(enterprise: Path, tmp_path: Path) -> Path:
    return fresh_clone(enterprise, tmp_path / "check")


def _push_relation_and_entities(proposer: Path) -> None:
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), entity_file(ADDED_B, "Added Beta"),
        relations_file(ENT_ENTITY_ID, ADDED_A),
    ]))


def test_accepting_a_relation_with_what_it_needs_reaches_main(remote, tmp_path: Path) -> None:
    proposer, reviewer, enterprise = remote
    _push_relation_and_entities(proposer)
    relation = _relation_id(reviewer)

    outcome = accept_changes(
        reviewer, REVIEW_ID, _chosen(reviewer, relation), include_needed=True, note="First slice", dry_run=False,
    )

    main = _on_main(enterprise, tmp_path)
    assert (main / entity_path(ADDED_A)).read_bytes() == (proposer / entity_path(ADDED_A)).read_bytes()
    assert ADDED_A in (main / outgoing_path(ENT_ENTITY_ID)).read_text(encoding="utf-8")
    assert not (main / entity_path(ADDED_B)).exists(), "what was not chosen stays on the branch"
    message = git(main, "log", "-1", "--format=%B")
    assert "Accept 2 of 3 changes proposed by ENG-PAYMENTS" in message and "First slice" in message
    assert f"Reviewed-from: {BRANCH} at" in message and f"Decision: {outcome.decision_id}" in message
    assert "Engagement: ENG-PAYMENTS" in message
    assert {(unit.key.artifact_id, included) for unit, included in outcome.accepted} == {
        (relation, False), (ADDED_A, True),
    }
    (decision,) = recorded_decisions(reviewer)
    assert decision.verdict == "accept" and decision.commit == outcome.commit
    standing = {u.key.artifact_id: u.standing for u in read_review(reviewer, REVIEW_ID).units}
    assert standing == {relation: "accepted", ADDED_A: "accepted", ADDED_B: "open"}
    assert outcome.closed is False


def test_a_selection_missing_what_it_needs_is_refused_and_nothing_is_pushed(remote) -> None:
    proposer, reviewer, enterprise = remote
    _push_relation_and_entities(proposer)
    before = git(enterprise, "ls-remote", "origin", "main")

    with pytest.raises(ReviewRefused) as refused:
        accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, _relation_id(reviewer)), include_needed=False,
                       note="", dry_run=False)

    assert refused.value.code == "needs_missing"
    assert [c.key for c in refused.value.concerns] == [ChangeKey("entity", ADDED_A)]
    assert git(enterprise, "ls-remote", "origin", "main") == before


def test_a_dry_run_answers_what_would_be_accepted_and_changes_nothing(remote) -> None:
    proposer, reviewer, enterprise = remote
    _push_relation_and_entities(proposer)
    before = git(enterprise, "ls-remote", "origin", "main")

    outcome = accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, _relation_id(reviewer)), include_needed=True,
                             note="", dry_run=True)

    assert outcome.dry_run and outcome.commit is None and len(outcome.accepted) == 2
    assert git(enterprise, "ls-remote", "origin", "main") == before
    assert recorded_decisions(reviewer) == ()


def test_a_change_the_proposer_changed_since_it_was_read_is_refused(remote) -> None:
    proposer, reviewer, _enterprise = remote
    _push_relation_and_entities(proposer)
    chosen = _chosen(reviewer, ADDED_B)
    push_review_branch(proposer, dict([entity_file(ADDED_B, "Added Beta, reworded")]))

    with pytest.raises(ReviewRefused) as refused:
        accept_changes(reviewer, REVIEW_ID, chosen, include_needed=False, note="", dry_run=False)

    assert refused.value.code == "review_moved"


def test_a_relation_is_carried_into_main_beside_the_relations_main_already_holds(remote, tmp_path: Path) -> None:
    proposer, reviewer, enterprise = remote
    commit_on_main(reviewer, dict([relations_file(ENT_ENTITY_ID, OTHER)]))
    refetch(proposer)
    git(proposer, "reset", "-q", "--hard", "origin/main")
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), relations_file(ENT_ENTITY_ID, OTHER, ADDED_A),
    ]))
    commit_on_main(reviewer, dict([relations_file(ENT_ENTITY_ID, OTHER, connection_type="archimate-aggregation")])
                   | {outgoing_path(ENT_ENTITY_ID): _both(reviewer)})

    accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, _relation_id(reviewer)), include_needed=True, note="",
                   dry_run=False)

    text = (_on_main(enterprise, tmp_path) / outgoing_path(ENT_ENTITY_ID)).read_text(encoding="utf-8")
    assert "archimate-aggregation" in text and ADDED_A in text and text.count("→") == 3


def _both(reviewer: Path) -> str:
    """The relations file main moves to: its association kept, an aggregation added by the enterprise itself."""
    from src.application.modeling.artifact_write_formatting import format_outgoing_markdown  # noqa: PLC0415

    return format_outgoing_markdown(
        source_entity=ENT_ENTITY_ID, version="0.1.0", status="draft", last_updated="2026-01-01",
        connections=[
            {"connection_type": "archimate-association", "target_entity": OTHER},
            {"connection_type": "archimate-aggregation", "target_entity": OTHER},
        ],
    )


def test_main_moving_once_during_an_accept_rebuilds_on_the_new_main(remote, tmp_path, monkeypatch) -> None:
    proposer, reviewer, enterprise = remote
    _push_relation_and_entities(proposer)
    other = fresh_clone(enterprise, tmp_path / "other")
    real_push = AcceptTree.push_to_main
    moved: list[bool] = []

    def push_after_main_moved(tree: AcceptTree) -> bool:
        if not moved:
            moved.append(True)
            commit_on_main(other, dict([entity_file("REQ@1000000708.Mv.moved-meanwhile", "Moved Meanwhile")]))
        return real_push(tree)

    monkeypatch.setattr(AcceptTree, "push_to_main", push_after_main_moved)

    outcome = accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, ADDED_B), include_needed=False, note="",
                             dry_run=False)

    main = _on_main(enterprise, tmp_path)
    assert (main / entity_path(ADDED_B)).is_file()
    assert (main / entity_path("REQ@1000000708.Mv.moved-meanwhile")).is_file()
    assert git(main, "rev-parse", "HEAD") == outcome.commit


def test_accepting_the_last_open_change_deletes_the_branch(remote) -> None:
    proposer, reviewer, enterprise = remote
    push_review_branch(proposer, dict([entity_file(ADDED_B, "Added Beta")]))

    outcome = accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, ADDED_B), include_needed=False, note="",
                             dry_run=False)

    assert outcome.closed is True
    assert git(enterprise, "ls-remote", "origin", BRANCH) == ""


def test_a_tree_that_does_not_verify_is_refused_with_the_verifiers_words(remote) -> None:
    proposer, reviewer, enterprise = remote
    push_review_branch(proposer, {entity_path(ADDED_B): "---\nartifact-id: " + ADDED_B + "\n---\nbroken\n"})
    before = git(enterprise, "ls-remote", "origin", "main")

    with pytest.raises(ReviewRefused) as refused:
        accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, ADDED_B), include_needed=False, note="", dry_run=False)

    assert refused.value.code == "does_not_verify"
    assert refused.value.concerns and refused.value.concerns[0].key == ChangeKey("entity", ADDED_B)
    assert git(enterprise, "ls-remote", "origin", "main") == before


def test_the_accept_worktree_reads_as_the_enterprise_repository(tmp_path: Path) -> None:
    assert infer_repo_scope(tmp_path / "arch-rehearsal-x" / ENTERPRISE_LEAF) == "enterprise"


def test_an_accept_stopped_between_push_and_record_is_recorded_before_the_next_decision(remote, monkeypatch) -> None:
    from src.infrastructure.enterprise_review import accept_intents, review_accept  # noqa: PLC0415

    proposer, reviewer, _enterprise = remote
    _push_relation_and_entities(proposer)

    def stopped(*_args: object) -> None:
        raise SystemExit("the process stopped")

    with monkeypatch.context() as patched:
        patched.setattr(review_accept, "record_decision", stopped)
        with pytest.raises(SystemExit):
            accept_changes(reviewer, REVIEW_ID, _chosen(reviewer, ADDED_B), include_needed=False, note="",
                           dry_run=False)
    assert recorded_decisions(reviewer) == ()

    refetch(reviewer)
    (recorded,) = accept_intents.resolve(reviewer)

    (decision,) = recorded_decisions(reviewer)
    assert decision.decision_id == recorded and decision.changes[0].key == ChangeKey("entity", ADDED_B)
