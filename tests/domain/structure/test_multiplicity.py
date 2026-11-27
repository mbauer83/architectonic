"""A multiplicity has one reading: `n`, `n..m`, `n..*`, `*`, with the upper bound not below the lower."""

from __future__ import annotations

import pytest

from src.domain.multiplicity import Multiplicity, parse_multiplicity


@pytest.mark.parametrize(
    ("text", "bounds"),
    [
        ("1", Multiplicity(1, 1)),
        ("0..1", Multiplicity(0, 1)),
        ("1..*", Multiplicity(1, None)),
        ("*", Multiplicity(0, None)),
        (" 2..5 ", Multiplicity(2, 5)),
    ],
)
def test_a_multiplicity_reads_as_its_bounds(text: str, bounds: Multiplicity) -> None:
    assert parse_multiplicity(text) == bounds


@pytest.mark.parametrize("text", ["5..2", "many", "1..", "..3", "-1", "1..2..3", ""])
def test_what_is_not_a_multiplicity_reads_as_none(text: str) -> None:
    """`5..2` is the regression: the connection-file verifier's own pattern accepted it (UML §7.8.8)."""
    assert parse_multiplicity(text) is None
