"""A take-back verifies both trees whole once, after the act, and answers only for the findings it introduced.

Owner walk 3: two take-backs took 16.6 s and 12.7 s while an accept took 85 ms. Each verified both trees whole
before the act and again after it, and each of those passes ran in full: a stored pass holding an advice could not
be read back, so nothing was ever reused. The trees are now verified after the act alone; only where that finds
something are they looked at as they were, to tell what the act introduced from what was there already.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.write.artifact_write import promotion_take_back
from src.infrastructure.write.artifact_write.promotion_take_back import take_back_promotions
from tests.infrastructure.promotion.test_a_rejected_promotion_is_taken_back import (
    _ENTITY,
    _promote_and_have_it_rejected,
)
from tests.support.promotion_relation_fixtures import PROMOTED, STATED, reference_to

_OLD = "E001: was there before the act (somewhere)"
_NEW = "E002: the act left a relation naming nothing (somewhere)"


def _found(monkeypatch: pytest.MonkeyPatch, *answers: list[str]) -> list[bool]:
    """Answer each whole verification in turn, and record whether the act's files were in place for each."""
    asked: list[bool] = []
    remaining = list(answers)

    def errors(act: promotion_take_back.Act) -> list[str]:
        asked.append((act.engagement_root / _ENTITY).is_file())
        return remaining.pop(0)

    monkeypatch.setattr(promotion_take_back, "_errors", errors)
    return asked


def test_trees_that_verify_after_the_act_are_verified_once(
    relations_workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(relations_workspace, tmp_path, STATED)
    asked = _found(monkeypatch, [])

    report = take_back_promotions(repo, notice, dry_run=False)

    assert report.executed and report.verification_errors == []
    assert asked == [True], "one whole verification, of the trees as the act leaves them"
    assert reference_to(engagement, PROMOTED) is None


def test_a_finding_that_was_there_before_does_not_stop_the_act(
    relations_workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(relations_workspace, tmp_path, STATED)
    asked = _found(monkeypatch, [_OLD], [_OLD])

    report = take_back_promotions(repo, notice, dry_run=False)

    assert report.executed and report.verification_errors == []
    assert asked == [True, False], "after the act, then the trees as they were before it"
    assert (engagement / _ENTITY).is_file() and reference_to(engagement, PROMOTED) is None, "the act stands"


def test_a_finding_the_act_introduced_is_named_and_undoes_it(
    relations_workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _client, engagement, _enterprise, repo = relations_workspace
    notice = _promote_and_have_it_rejected(relations_workspace, tmp_path, STATED)
    _found(monkeypatch, [_OLD, _NEW], [_OLD])

    report = take_back_promotions(repo, notice, dry_run=False)

    assert not report.executed and report.verification_errors == [_NEW]
    assert not (engagement / _ENTITY).is_file() and reference_to(engagement, PROMOTED) is not None, "undone"
