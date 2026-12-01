"""Unit tests for the TLP classification ordering and publishability boundary."""

from __future__ import annotations

import pytest

from src.domain.assurance.classification import (
    PUBLISHABLE_CEILING,
    TLP_AMBER,
    TLP_AMBER_STRICT,
    TLP_CLEAR,
    TLP_GREEN,
    TLP_ORDER,
    TLP_RED,
    TLP_WHITE,
    content_rank,
    exceeds_ceiling,
    is_publishable,
    normalize_tlp,
    tlp_rank,
)


def test_order_is_ascending_sensitivity() -> None:
    """TLP 2.0 (owner, 2026-12-01): CLEAR, and AMBER+STRICT between AMBER and RED."""
    assert TLP_ORDER == (TLP_CLEAR, TLP_GREEN, TLP_AMBER, TLP_AMBER_STRICT, TLP_RED)
    assert (
        tlp_rank(TLP_CLEAR) < tlp_rank(TLP_GREEN) < tlp_rank(TLP_AMBER) < tlp_rank(TLP_AMBER_STRICT)
        < tlp_rank(TLP_RED)
    )


def test_amber_strict_is_its_own_level_and_no_longer_read_as_amber() -> None:
    assert normalize_tlp("TLP:AMBER+STRICT") == TLP_AMBER_STRICT
    assert normalize_tlp(" tlp:amber+strict ") == TLP_AMBER_STRICT
    assert exceeds_ceiling(TLP_AMBER_STRICT, TLP_AMBER), "an AMBER reader is not shown AMBER+STRICT"
    assert not exceeds_ceiling(TLP_AMBER_STRICT, TLP_AMBER_STRICT)
    assert content_rank(TLP_AMBER_STRICT) < content_rank(TLP_RED)


def test_white_is_an_alias_of_clear() -> None:
    assert normalize_tlp(TLP_WHITE) == TLP_CLEAR
    assert tlp_rank(TLP_WHITE) == tlp_rank(TLP_CLEAR)
    assert not exceeds_ceiling(TLP_WHITE, TLP_CLEAR) and not exceeds_ceiling(TLP_CLEAR, TLP_WHITE)


@pytest.mark.parametrize(
    ("value", "expected"),
    [(TLP_CLEAR, True), (TLP_WHITE, True), (TLP_GREEN, True), (TLP_AMBER, False), (TLP_AMBER_STRICT, False),
     (TLP_RED, False)],
)
def test_publishable_boundary_at_green(value: str, expected: bool) -> None:
    assert is_publishable(value) is expected


def test_publishable_ceiling_is_green() -> None:
    assert PUBLISHABLE_CEILING == TLP_GREEN


def test_normalize_is_case_and_whitespace_insensitive() -> None:
    assert normalize_tlp("  tlp:green ") == TLP_GREEN


def test_unknown_or_blank_defaults_to_conservative_confidential() -> None:
    # Unclassified / malformed content is treated as confidential (AMBER), not publishable.
    assert normalize_tlp(None) == TLP_AMBER
    assert normalize_tlp("nonsense") == TLP_AMBER
    assert is_publishable(None) is False
    assert is_publishable("") is False
