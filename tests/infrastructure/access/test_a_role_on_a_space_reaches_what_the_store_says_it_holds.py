"""A role on a space reaches what the access store says the space holds. [4.1, 4.3, 4.7]

Nothing here hands the access runtime a list of spaces: they are made in the store, as a system
administrator makes them, and the mask and the reader's scope follow from that — for a role on the space's
part of one engagement, and for a role on the space itself, which reaches its content in every engagement.
"""

from __future__ import annotations

from pathlib import Path

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.access.scope_mask import Cell
from src.application.identity.records import SpaceMember
from src.application.identity.roles import assign_role
from src.application.identity.spaces import change_space, create_space
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, SessionCredential
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

OTHER = "ENG-B"


def _served(tmp_path: Path) -> tuple[ServedAccounts, str]:
    served = serving_accounts(tmp_path)
    space = create_space(
        served.identity, name="front", actor="t",
        members=[SpaceMember(ENGAGEMENT, "entity", "open"), SpaceMember(OTHER, "diagram", "views")],
    )
    return served, space.id


def _reader_on(served: ServedAccounts, scope: GrantScope) -> Principal:
    ada = account(served.identity, "ada", role=None)
    assign_role(served.identity, Grant("account", ada.id, READER, scope), actor="t", now=NOW)
    return Principal(ada.id, SessionCredential("ses_1"))


def test_a_role_on_a_spaces_part_of_an_engagement_reads_the_groups_placed_there(tmp_path: Path) -> None:
    served, _space = _served(tmp_path)
    ada = _reader_on(served, GrantScope(ENGAGEMENT, "front"))

    scope = served.access.visibility_of(ada)

    assert scope.admits("engagement", "entity", "open") and scope.admits("engagement", "connection", "open")
    assert not scope.admits("engagement", "entity", "closed")
    assert not scope.admits("engagement", "entity", "uncategorized"), "content in no space needs the engagement"
    assert not scope.admits("engagement", "diagram", "open"), "only what the space holds, kind by kind"


def test_a_role_on_the_space_itself_reaches_it_in_every_engagement(tmp_path: Path) -> None:
    served, _space = _served(tmp_path)
    ada = _reader_on(served, GrantScope(space="front"))

    here = served.access.visibility_of(ada)
    there = served.access.at(OTHER, None).visibility_of(ada)

    assert here.admits("engagement", "entity", "open") and not here.admits("engagement", "diagram", "views")
    assert there.admits("engagement", "diagram", "views") and not there.admits("engagement", "entity", "open")


def test_a_role_on_its_part_of_one_engagement_does_not_reach_another(tmp_path: Path) -> None:
    served, _space = _served(tmp_path)
    ada = _reader_on(served, GrantScope(ENGAGEMENT, "front"))

    elsewhere = served.access.at(OTHER, None)

    assert not elsewhere.mask_of(ada).permits("read", Cell(OTHER, "front", "diagram"))
    assert not elsewhere.visibility_of(ada).admits("engagement", "diagram", "views")


def test_what_a_space_holds_is_followed_at_the_next_request(tmp_path: Path) -> None:
    """Changing a space is a change of the access store, so the mask's state moves with it."""
    served, space = _served(tmp_path)
    ada = _reader_on(served, GrantScope(ENGAGEMENT, "front"))
    before = served.access.visibility_of(ada)

    change_space(served.identity, space, members=[SpaceMember(ENGAGEMENT, "entity", "closed")], actor="t")
    after = served.access.visibility_of(ada)

    assert before.admits("engagement", "entity", "open") and not after.admits("engagement", "entity", "open")
    assert after.admits("engagement", "entity", "closed")


def test_a_space_that_holds_an_engagement_whole_reads_all_of_its_groups(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    create_space(served.identity, name="everything", members=[SpaceMember(ENGAGEMENT)], actor="t")
    ada = _reader_on(served, GrantScope(ENGAGEMENT, "everything"))

    scope = served.access.visibility_of(ada)

    assert scope.admits("engagement", "entity", "any-group") and scope.admits("engagement", "document", "any")


def test_the_grid_is_drawn_over_the_spaces_the_store_holds(tmp_path: Path) -> None:
    served, _space = _served(tmp_path)

    assert served.access.declared_spaces() == frozenset({"front"})
    assert Cell(ENGAGEMENT, "front", "entity") in served.access.grid()
