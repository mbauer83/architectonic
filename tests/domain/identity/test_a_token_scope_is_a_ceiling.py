"""A token's scope: read by default, never administration, and stored as it was minted."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.domain.identity.token_scope import TokenScope, TokenScopeInvalid

_names = st.frozensets(st.text(min_size=1, max_size=12), max_size=3)
_scopes = st.builds(
    TokenScope,
    engagements=st.frozensets(st.text(min_size=1, max_size=12), min_size=1, max_size=3),
    write=st.booleans(),
    spaces=_names,
    assurance=st.booleans(),
    destructive=st.booleans(),
)


@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
def test_a_scope_stating_only_its_engagement_reads_and_nothing_more() -> None:
    scope = TokenScope(engagements=frozenset({"ENG-A"}))

    assert scope.admits_action("read")
    assert not scope.admits_action("write")
    assert not scope.assurance
    assert not scope.destructive


@given(_scopes)
@pytest.mark.verifies("REQ@1796315253.I4iSI0v")
def test_no_scope_admits_administration(scope: TokenScope) -> None:
    assert not scope.admits_action("administer")


def test_write_is_an_opt_in() -> None:
    assert TokenScope(engagements=frozenset({"ENG-A"}), write=True).admits_action("write")


def test_a_scope_reaches_only_the_engagements_it_names() -> None:
    scope = TokenScope(engagements=frozenset({"ENG-A"}))

    assert scope.admits_engagement("ENG-A")
    assert not scope.admits_engagement("ENG-B")


def test_a_scope_naming_spaces_reaches_those_and_nothing_outside_them() -> None:
    scope = TokenScope(engagements=frozenset({"ENG-A"}), spaces=frozenset({"front"}))

    assert scope.admits_space("front")
    assert not scope.admits_space("back")
    assert not scope.admits_space(None), "content in no space is the engagement's, which the token is not for"


@given(st.one_of(st.none(), st.text(max_size=12)))
def test_a_scope_naming_no_space_is_not_narrowed(space: str | None) -> None:
    assert TokenScope(engagements=frozenset({"ENG-A"})).admits_space(space)


@pytest.mark.parametrize("engagements", [frozenset(), frozenset({""})])
def test_a_scope_naming_no_engagement_is_refused(engagements: frozenset[str]) -> None:
    with pytest.raises(TokenScopeInvalid):
        TokenScope(engagements=engagements)


@given(_scopes)
def test_a_stored_scope_reads_back_as_written(scope: TokenScope) -> None:
    assert TokenScope.from_record(scope.to_record()) == scope


@pytest.mark.parametrize(
    "damage",
    [
        {"write": "yes"},
        {"write": 1},
        {"engagements": "ENG-A"},
        {"engagements": []},
        {"spaces": None},
        {"destructive": None},
    ],
)
def test_a_stored_scope_of_another_shape_is_refused_not_narrowed_or_widened(damage: dict[str, object]) -> None:
    record = {**TokenScope(engagements=frozenset({"ENG-A"})).to_record(), **damage}

    with pytest.raises(TokenScopeInvalid):
        TokenScope.from_record(record)


@pytest.mark.parametrize("missing", ["engagements", "write", "spaces", "assurance", "destructive"])
def test_a_stored_scope_missing_a_field_is_refused(missing: str) -> None:
    record = TokenScope(engagements=frozenset({"ENG-A"})).to_record()
    del record[missing]

    with pytest.raises(TokenScopeInvalid):
        TokenScope.from_record(record)
