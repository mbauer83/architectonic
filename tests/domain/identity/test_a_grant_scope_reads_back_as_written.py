"""A grant's scope, written into the identity store and read back by the one module that does both."""

from __future__ import annotations

import pytest
from hypothesis import given
from hypothesis import strategies as st

from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope, GrantScopeInvalid

# What the form permits: any name without the two separators and without surrounding blanks.
_name = st.text(min_size=1, max_size=24).filter(
    lambda text: "/" not in text and ":" not in text and text == text.strip()
)
_scopes = st.one_of(
    st.just(DEPLOYMENT_SCOPE),
    st.builds(GrantScope, engagement=_name),
    st.builds(GrantScope, engagement=_name, space=_name),
)


@given(_scopes)
def test_every_scope_the_form_permits_reads_back(scope: GrantScope) -> None:
    assert GrantScope.from_text(scope.text) == scope


def test_the_four_forms() -> None:
    assert DEPLOYMENT_SCOPE.text == "deployment"
    assert GrantScope("ENG-A").text == "engagement:ENG-A"
    assert GrantScope(space="core").text == "space:core"
    assert GrantScope("ENG-A", "core").text == "space:ENG-A/core"


@pytest.mark.parametrize(
    "text", ["", "engagement:", "space:", "space:/core", "space:ENG-A/", "space:a/b/c", "repo:x", "Deployment"],
)
def test_text_that_names_no_scope_is_refused(text: str) -> None:
    with pytest.raises(GrantScopeInvalid):
        GrantScope.from_text(text)


@pytest.mark.parametrize("name", ["a/b", "a:b", " a", ""])
def test_a_name_that_would_read_as_another_scope_is_refused(name: str) -> None:
    with pytest.raises(GrantScopeInvalid):
        GrantScope(engagement=name)
    with pytest.raises(GrantScopeInvalid):
        GrantScope(engagement="ENG-A", space=name)


def test_a_space_alone_is_the_space_in_every_engagement() -> None:
    """Spaces are the deployment's: a grant on one reaches what it holds wherever that is filed."""
    everywhere = GrantScope.from_text("space:core")

    assert (everywhere.engagement, everywhere.space) == (None, "core")
    assert GrantScope("ENG-A", "core").within(everywhere) and not everywhere.within(GrantScope("ENG-A"))


def test_what_lies_within_what() -> None:
    engagement, space = GrantScope("ENG-A"), GrantScope("ENG-A", "core")

    assert space.within(engagement) and engagement.within(DEPLOYMENT_SCOPE) and space.within(space)
    assert not engagement.within(space)
    assert not DEPLOYMENT_SCOPE.within(engagement)
    assert not GrantScope("ENG-B").within(engagement)
    assert not GrantScope("ENG-A", "other").within(space)
