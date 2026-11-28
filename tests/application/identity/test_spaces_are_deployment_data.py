"""Spaces are the deployment's: made in the access store, holding content groups of engagements. [4.1, 4.2]

No repository says anything about spaces. A system administrator makes one and says what it holds; a
content group is in one space at most; a space that role assignments name is neither renamed nor removed
from under them.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.identity.context import IdentityRefused
from src.application.identity.records import SpaceMember
from src.application.identity.roles import assign_role
from src.application.identity.spaces import change_space, content_of, create_space, delete_space
from src.domain.identity.grant_scope import GrantScope
from tests.support.identity_fixtures import NOW, account, identity_in

PAYMENTS = SpaceMember("ENG-A", "entity", "payments")
PAYMENT_VIEWS = SpaceMember("ENG-A", "diagram", "payments")
LEDGER = SpaceMember("ENG-B", "entity", "ledger")


def _content(identity, engagement: str):  # type: ignore[no-untyped-def]
    with identity.store.reading() as view:
        return content_of(view, engagement)


class TestWhatASpaceHolds:
    def test_groups_of_several_engagements_each_seen_from_its_own(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)

        create_space(identity, name="money", members=[PAYMENTS, PAYMENT_VIEWS, LEDGER], actor="t")

        assert _content(identity, "ENG-A") == {
            "money": {
                "entity": frozenset({"payments"}), "connection": frozenset({"payments"}),
                "diagram": frozenset({"payments"}),
            },
        }
        assert _content(identity, "ENG-B")["money"]["entity"] == frozenset({"ledger"})

    def test_a_whole_engagement_is_every_group_of_it(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)

        create_space(identity, name="all-of-b", members=[SpaceMember("ENG-B")], actor="t")

        assert _content(identity, "ENG-B") == {
            "all-of-b": {"entity": None, "connection": None, "diagram": None, "document": None},
        }
        assert _content(identity, "ENG-A") == {"all-of-b": {}}

    def test_a_space_that_holds_nothing_here_is_still_named(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)

        create_space(identity, name="empty", actor="t")

        assert _content(identity, "ENG-A") == {"empty": {}}


class TestTheRules:
    def test_a_content_group_is_in_one_space_at_most(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        create_space(identity, name="money", members=[PAYMENTS], actor="t")

        with pytest.raises(IdentityRefused) as refused:
            create_space(identity, name="other", members=[PAYMENTS], actor="t")

        assert refused.value.code == "space_member_placed"
        with identity.store.reading() as view:
            assert [space.name for space in view.spaces()] == ["money"], "the refused space was not made"

    def test_groups_of_different_kinds_that_share_a_name_are_different_groups(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        create_space(identity, name="model", members=[PAYMENTS], actor="t")

        create_space(identity, name="pictures", members=[PAYMENT_VIEWS], actor="t")

        assert _content(identity, "ENG-A")["pictures"] == {"diagram": frozenset({"payments"})}

    def test_what_a_space_holds_is_replaced_as_a_whole(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        space = create_space(identity, name="money", members=[PAYMENTS, LEDGER], actor="t")

        change_space(identity, space.id, members=[LEDGER], actor="t")

        assert _content(identity, "ENG-A") == {"money": {}}
        assert _content(identity, "ENG-B")["money"]["entity"] == frozenset({"ledger"})

    @pytest.mark.parametrize("name", ["", "Money", "two words", "a/b", "a:b", "-leading"])
    def test_a_name_a_role_assignment_could_not_carry_is_refused(self, tmp_path: Path, name: str) -> None:
        with pytest.raises(IdentityRefused) as refused:
            create_space(identity_in(tmp_path), name=name, actor="t")

        assert refused.value.code == "space_name"

    def test_two_spaces_do_not_share_a_name(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        create_space(identity, name="money", actor="t")

        with pytest.raises(IdentityRefused) as refused:
            create_space(identity, name="money", actor="t")

        assert refused.value.code == "space_exists"

    def test_a_member_that_names_half_a_group_is_refused(self, tmp_path: Path) -> None:
        with pytest.raises(IdentityRefused) as refused:
            create_space(identity_in(tmp_path), name="x", members=[SpaceMember("ENG-A", "entity", "")], actor="t")

        assert refused.value.code == "space_member"


class TestASpaceThatRolesAreAssignedOn:
    def _with_a_role(self, tmp_path: Path):  # type: ignore[no-untyped-def]
        identity = identity_in(tmp_path)
        space = create_space(identity, name="money", members=[PAYMENTS], actor="t")
        ada = account(identity, "ada", role=None)
        assign_role(identity, Grant("account", ada.id, READER, GrantScope("ENG-A", "money")), actor="t", now=NOW)
        return identity, space, ada

    def test_is_not_removed_from_under_them(self, tmp_path: Path) -> None:
        identity, space, _ada = self._with_a_role(tmp_path)

        with pytest.raises(IdentityRefused) as refused:
            delete_space(identity, space.id, actor="t")

        assert refused.value.code == "space_in_use"

    def test_is_not_renamed_from_under_them_but_is_described_and_filled(self, tmp_path: Path) -> None:
        identity, space, _ada = self._with_a_role(tmp_path)

        with pytest.raises(IdentityRefused):
            change_space(identity, space.id, name="finance", actor="t")
        described = change_space(identity, space.id, description="Money in and out", members=[LEDGER], actor="t")

        assert (described.name, described.description) == ("money", "Money in and out")

    def test_one_no_role_names_is_removed_with_what_it_said_it_held(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        space = create_space(identity, name="money", members=[PAYMENTS], actor="t")

        delete_space(identity, space.id, actor="t")

        assert _content(identity, "ENG-A") == {}
        create_space(identity, name="again", members=[PAYMENTS], actor="t")


class TestAGrantOnASpace:
    def test_the_space_everywhere_and_its_part_of_one_engagement_are_written_and_read_back(self) -> None:
        everywhere, part = GrantScope(space="money"), GrantScope("ENG-A", "money")

        assert (everywhere.text, part.text) == ("space:money", "space:ENG-A/money")
        assert GrantScope.from_text(everywhere.text) == everywhere
        assert GrantScope.from_text(part.text) == part

    def test_a_part_is_inside_the_space_and_inside_its_engagement_and_not_the_other_way(self) -> None:
        everywhere, part, engagement = GrantScope(space="money"), GrantScope("ENG-A", "money"), GrantScope("ENG-A")

        assert part.within(everywhere) and part.within(engagement) and part.within(GrantScope())
        assert not everywhere.within(part) and not everywhere.within(engagement)
        assert not GrantScope("ENG-B", "money").within(part)
        assert not GrantScope(space="other").within(everywhere)
        assert everywhere.within(GrantScope())
