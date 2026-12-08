"""A candidate as one reader may see it, and their edit laid back over what they may not. [B199]

Against a reach the test states: `APP@1.Hidden` is stored and hidden, `APP@3.Gone` is stored nowhere, and the
rest is read.
"""

from __future__ import annotations

from dataclasses import replace

import pytest

from src.application.change_sets.candidate_architecture import CandidateArchitecture
from src.application.change_sets.candidate_reach import (
    NotWithinReach,
    kept_outside_reach,
    refuse_what_is_not_read,
    within_reach,
)
from tests.support.change_sets import candidate, change_set, edit

SEEN, HIDDEN, OTHER, GONE = "APP@1000000001.Seen", "APP@1000000002.Hidden", "APP@1000000004.Other", "APP@3.Gone"


class _Reach:
    def sees(self, reference: str) -> bool:
        return reference != HIDDEN

    def finds(self, reference: str) -> bool:
        return reference in {SEEN, OTHER}


REACH = _Reach()


def _mixed() -> CandidateArchitecture:
    return candidate(
        edit(SEEN, "name", "Seen Reworked"), edit(HIDDEN, "name", "Hidden Reworked"),
        scope=(HIDDEN, SEEN), satisfies=(HIDDEN,), diagram=HIDDEN,
    )


def test_what_the_reader_may_not_see_is_left_out_and_counted() -> None:
    seen = within_reach(_mixed(), REACH)

    assert seen.outside == 4  # one each: in the scope, in what it satisfies, the diagram, an operation
    assert seen.candidate.scope == (SEEN,) and seen.candidate.satisfies == () and seen.candidate.diagram is None
    assert [op.claim.subject for op in seen.candidate.changes.operations] == [SEEN]


def test_a_candidate_naming_nothing_hidden_is_itself() -> None:
    whole = candidate(edit(SEEN, "name", "x"), scope=(SEEN, GONE))

    assert within_reach(whole, REACH).candidate is whole and within_reach(whole, REACH).outside == 0


def test_an_edit_over_what_was_seen_keeps_the_rest_in_its_place() -> None:
    stored = _mixed()
    seen = within_reach(stored, REACH).candidate

    kept = kept_outside_reach(stored, replace(seen, name="Renamed"), REACH)

    assert kept == replace(stored, name="Renamed")


def test_a_changed_list_is_the_readers_with_the_hidden_after_it() -> None:
    stored = _mixed()
    seen = within_reach(stored, REACH).candidate

    kept = kept_outside_reach(stored, replace(seen, scope=(OTHER,), changes=change_set()), REACH)

    assert kept.scope == (OTHER, HIDDEN)
    assert [op.claim.subject for op in kept.changes.operations] == [HIDDEN]


def test_a_reader_cannot_move_a_candidate_off_a_diagram_they_cannot_see() -> None:
    stored = _mixed()
    seen = within_reach(stored, REACH).candidate

    with pytest.raises(NotWithinReach):
        kept_outside_reach(stored, replace(seen, diagram=OTHER), REACH)


def test_naming_a_hidden_id_and_an_id_of_nothing_are_refused_in_the_same_words() -> None:
    def refusal(named: str) -> str:
        with pytest.raises(NotWithinReach) as refused:
            refuse_what_is_not_read([SEEN, named], frozenset(), REACH)
        return str(refused.value).replace(named, "<named>")

    assert refusal(HIDDEN) == refusal("APP@1000000005.Nothing")


def test_an_id_already_answered_stays_nameable_and_prose_is_not_an_id() -> None:
    refuse_what_is_not_read([GONE, "the checkout must be fast"], frozenset({GONE}), REACH)
