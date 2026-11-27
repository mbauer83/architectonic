"""The sentinel link's writers and its one reader agree, over every target the syntax permits.

Stated over what the link permits, not over the ids written today: a target may hold `]` (escaped on the way out)
and a label may hold spaces and `]`; both forms — the label after the target, and the clause of its own — must read
back to the same target.
"""

from __future__ import annotations

import pytest

from src.infrastructure.rendering.sentinel_links import sentinel_clause, sentinel_link, sentinel_of

_TARGETS = ("SEQ@1781338374.Stage0.stage-and-commit", "a2", "lane_caller", "odd]id", "x%y")
_LABELS = ("Log in", "Stage and Commit a Change", "a [bracketed] label", "x")


@pytest.mark.parametrize("target", _TARGETS)
@pytest.mark.parametrize("label", _LABELS)
def test_a_labelled_link_reads_back_to_its_target(target: str, label: str) -> None:
    assert sentinel_of(f"ref over a, b : {sentinel_link(target, label)}") == target


@pytest.mark.parametrize("target", _TARGETS)
def test_a_clause_reads_back_to_its_target(target: str) -> None:
    assert sentinel_of(f'partition "Checkout" {sentinel_clause(target)} {{') == target


def test_a_line_without_a_sentinel_reads_as_none() -> None:
    assert sentinel_of("a -> b: [[https://example.org docs]]") is None
