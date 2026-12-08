"""A review is read on three sides, and each change knows what it needs. [B162 slice 3]

Each dependency edge has a change set where only that edge makes a selection inconsistent: the test selects
the change without what it needs and expects the graph to refuse it, naming the need. Real repositories and a
bare remote: the proposer pushes a working branch, the reviewer reads a second clone.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.review_read import ReviewRead
from src.application.modeling.review_units import ChangeKey
from src.infrastructure.enterprise_review import reviews
from src.infrastructure.enterprise_review.reviews import read_review, read_reviews
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, valid_entity_md
from tests.support.review_branch_fixtures import (
    ADDED_A,
    ADDED_B,
    DIAGRAM_ID,
    DOC_ID,
    DOC_TWO_ID,
    REVIEW_ID,
    commit_on_main,
    diagram_file,
    document_file,
    entity_file,
    entity_path,
    fresh_clone,
    push_review_branch,
    refetch,
    relations_file,
)


@pytest.fixture
def remote(submission_workspace, tmp_path: Path) -> tuple[Path, Path]:
    """The proposer's clone and the reviewer's clone of one enterprise remote."""
    _engagement, enterprise, _repo = submission_workspace
    return fresh_clone(enterprise, tmp_path / "proposer"), fresh_clone(enterprise, tmp_path / "reviewer")


def _read(reviewer: Path) -> ReviewRead:
    refetch(reviewer)
    return read_review(reviewer, REVIEW_ID)


def _key_of(review: ReviewRead, artifact_id: str) -> ChangeKey:
    return next(unit.key for unit in review.units if unit.key.artifact_id == artifact_id)


def _relation_key(review: ReviewRead) -> ChangeKey:
    return next(unit.key for unit in review.units if unit.key.kind == "relation")


def _refused_needs(review: ReviewRead, chosen: ChangeKey) -> set[str]:
    refusal = review.graph.refusal([chosen])
    assert refusal is not None and refusal.code == "needs_missing", refusal
    return {key.artifact_id for key in refusal.concerns}


def test_a_relation_needs_the_entity_the_branch_adds_at_its_end(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha"), relations_file(ENT_ENTITY_ID, ADDED_A)]))

    review = _read(reviewer)
    relation = _relation_key(review)

    assert _refused_needs(review, relation) == {ADDED_A}
    assert review.graph.refusal(review.graph.closure([relation])) is None
    assert review.graph.needs(_key_of(review, ADDED_A)) == frozenset(), "an entity does not need what points at it"


def test_a_relation_to_an_entity_on_main_needs_nothing(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([relations_file(ENT_ENTITY_ID, "REQ@1000000605.WfTwo")]))

    review = _read(reviewer)

    assert review.graph.refusal([_relation_key(review)]) is None


def test_a_diagram_needs_the_entity_it_draws_that_the_branch_adds(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), diagram_file(DIAGRAM_ID, entities=[ADDED_A, ENT_ENTITY_ID]),
    ]))

    review = _read(reviewer)

    assert _refused_needs(review, ChangeKey("diagram", DIAGRAM_ID)) == {ADDED_A}


def test_a_document_needs_the_entity_it_links_to_that_the_branch_adds(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), document_file(DOC_ID, "Review Standard", links_to=[entity_path(ADDED_A)]),
    ]))

    review = _read(reviewer)

    assert _refused_needs(review, ChangeKey("document", DOC_ID)) == {ADDED_A}


def test_documents_that_link_each_other_move_together(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    one, two = (
        document_file(DOC_ID, "Review Standard", links_to=[f"docs/standard/{DOC_TWO_ID}.md"]),
        document_file(DOC_TWO_ID, "Second Standard", links_to=[f"docs/standard/{DOC_ID}.md"]),
    )
    push_review_branch(proposer, dict([one, two]))

    review = _read(reviewer)

    assert review.graph.moves_with(ChangeKey("document", DOC_ID)) == {ChangeKey("document", DOC_TWO_ID)}


def test_a_file_no_reader_claims_is_needed_by_every_other_change(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, {**dict([entity_file(ADDED_A, "Added Alpha")]), "groups/review.yaml": "name: x\n"})

    review = _read(reviewer)

    assert _refused_needs(review, _key_of(review, ADDED_A)) == {"groups/review.yaml"}


def test_removing_an_entity_needs_the_removal_of_the_relation_main_draws_to_it(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    commit_on_main(reviewer, dict([entity_file(ADDED_B, "On Main"), relations_file(ENT_ENTITY_ID, ADDED_B)]))
    refetch(proposer)
    git_reset(proposer)
    push_review_branch(proposer, {}, removes=[entity_path(ADDED_B), "model/motivation/requirement/"
                                             f"{ENT_ENTITY_ID}.outgoing.md"])

    review = _read(reviewer)
    removal = ChangeKey("entity", ADDED_B)

    assert _refused_needs(review, removal) == {_relation_key(review).artifact_id}


def test_a_removal_main_still_refers_to_from_elsewhere_cannot_be_accepted(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    commit_on_main(reviewer, dict([entity_file(ADDED_B, "On Main"), relations_file(ENT_ENTITY_ID, ADDED_B)]))
    refetch(proposer)
    git_reset(proposer)
    push_review_branch(proposer, {}, removes=[entity_path(ADDED_B)])

    review = _read(reviewer)

    assert "main refers to it" in (review.graph.blocked_by(ChangeKey("entity", ADDED_B)) or "")


def test_standings_follow_what_main_says_now(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([
        entity_file(ADDED_A, "Added Alpha"), (entity_path(ENT_ENTITY_ID), valid_entity_md(ENT_ENTITY_ID, "Renamed")),
        entity_file(ADDED_B, "Added Beta"),
    ]))
    commit_on_main(reviewer, {
        **dict([entity_file(ADDED_A, "Added Alpha")]),
        entity_path(ENT_ENTITY_ID): valid_entity_md(ENT_ENTITY_ID, "Renamed On Main"),
    })

    review = _read(reviewer)
    standing = {unit.key.artifact_id: unit.standing for unit in review.units}

    assert standing == {ADDED_A: "upstream", ENT_ENTITY_ID: "moved_upstream", ADDED_B: "open"}
    assert review.origin.engagement == "ENG-PAYMENTS" and review.origin.submitted_by == "m.keller"


def test_what_main_gained_after_the_fork_is_not_a_change_of_the_branch(remote: tuple[Path, Path]) -> None:
    proposer, reviewer = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha")]))
    commit_on_main(reviewer, dict([entity_file(ADDED_B, "Landed On Main")]))

    (review,) = (refetch(reviewer), read_reviews(reviewer))[1]

    assert [unit.key.artifact_id for unit in review.units] == [ADDED_A]


def git_reset(proposer: Path) -> None:
    from tests.support.git_workflow_fixtures import git  # noqa: PLC0415

    git(proposer, "checkout", "-q", "main")
    git(proposer, "reset", "-q", "--hard", "origin/main")


def test_an_added_artifact_is_shown_by_the_fields_it_fills(remote: tuple[Path, Path]) -> None:
    """A field the added artifact leaves empty is no change: `main` says nothing there and neither does it."""
    proposer, reviewer = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha")]))

    (unit,) = _read(reviewer).units
    shown = {field.field: field.after for field in unit.fields}

    assert shown["name"] == "Added Alpha"
    assert all(after not in (None, "") for after in shown.values()), shown


def test_a_review_is_read_again_only_when_something_it_reads_moved(remote: tuple[Path, Path], monkeypatch) -> None:
    """The list, the page and the header's count ask for the same read; three indexes are opened for it once,
    and again when `main`, the branch or the decisions moved."""
    proposer, reviewer = remote
    push_review_branch(proposer, dict([entity_file(ADDED_A, "Added Alpha")]))
    first = _read(reviewer)
    opened: list[str] = []
    sides = reviews.review_sides

    def counted(root: Path, branch, upstream: str):
        opened.append(upstream)
        return sides(root, branch, upstream)

    monkeypatch.setattr(reviews, "review_sides", counted)

    assert _read(reviewer) is first and opened == []

    commit_on_main(reviewer, dict([entity_file(ADDED_B, "Main Gained Beta")]))
    moved = _read(reviewer)

    assert len(opened) == 1 and moved.main != first.main
    assert [unit.standing for unit in moved.units] == ["open"]
