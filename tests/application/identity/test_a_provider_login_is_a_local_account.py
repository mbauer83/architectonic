"""Single sign-on establishes who is asking; the principal is a local account. [8.1; C17]"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.identity.accounts import add_member, create_group, disable_account, purge_deactivated
from src.application.identity.context import IdentityRefused
from src.application.identity.records import DEPLOYMENT, SYSTEM_ADMINISTRATOR, RoleAssignment
from src.application.identity.sessions import LoggedIn, LoginRefused, log_in, principal_of_session
from src.application.identity.single_sign_on import GroupMapping, ProviderIdentity, sign_in
from src.application.identity.system_administrators import groups_of, is_system_administrator, owner_assignment
from src.domain.identity.principal import PrincipalId
from tests.support.identity_fixtures import NOW, PASSWORD, account, identity_in

_ISSUER = "https://login.example.org/realms/main"
_NOBODY = GroupMapping({})


def _ada(**claims: object) -> ProviderIdentity:
    return ProviderIdentity(_ISSUER, "sub-ada", username="ada", email="ada@example.org", name="Ada L.", **claims)  # type: ignore[arg-type]


def _groups(identity, principal_id: PrincipalId) -> frozenset[str]:  # type: ignore[no-untyped-def]
    with identity.store.reading() as view:
        return groups_of(view, principal_id, NOW)


class TestTheAccount:
    def test_the_first_login_creates_an_account_with_no_password_and_a_session(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)

        logged_in = sign_in(identity, _ada(), _NOBODY, now=NOW)

        assert principal_of_session(identity, logged_in.session_id, now=NOW) == logged_in.principal
        with identity.store.reading() as view:
            made = view.account(logged_in.principal.id)
        assert made is not None
        assert (made.login, made.email, made.display_name, made.password_hash) == (
            "ada", "ada@example.org", "Ada L.", None,
        )

    def test_the_second_login_is_the_same_account_whatever_the_name_is_now(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        first = sign_in(identity, _ada(), _NOBODY, now=NOW)

        renamed = ProviderIdentity(_ISSUER, "sub-ada", username="ada.lovelace", email="al@example.org")
        second = sign_in(identity, renamed, _NOBODY, now=NOW + 60)

        assert second.principal.id == first.principal.id

    def test_a_provider_name_that_matches_a_local_account_does_not_become_it(self, tmp_path: Path) -> None:
        """Otherwise whoever controls a name at the provider takes over the local account of that name."""
        identity = identity_in(tmp_path)
        local_owner = account(identity, "ada", administrator=True)
        provided = ProviderIdentity(_ISSUER, "sub-ada", username="ada", email="ada@provider.example", name="Ada L.")

        logged_in = sign_in(identity, provided, _NOBODY, now=NOW)

        assert logged_in.principal.id != local_owner.id
        with identity.store.reading() as view:
            made = view.account(logged_in.principal.id)
            assert made is not None and made.login == "ada@login.example.org"
            assert not is_system_administrator(view, logged_in.principal.id, NOW)

    def test_the_same_subject_at_another_issuer_is_another_account(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        here = sign_in(identity, _ada(), _NOBODY, now=NOW)

        elsewhere = sign_in(identity, ProviderIdentity("https://other.example.org", "sub-ada"), _NOBODY, now=NOW)

        assert elsewhere.principal.id != here.principal.id

    def test_a_disabled_account_does_not_come_back_in_through_the_provider(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        first = sign_in(identity, _ada(), _NOBODY, now=NOW)
        disable_account(identity, first.principal.id, now=NOW)

        with pytest.raises(IdentityRefused):
            sign_in(identity, _ada(), _NOBODY, now=NOW + 60)

    def test_purging_the_account_removes_the_providers_subject_with_it(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        first = sign_in(identity, _ada(), _NOBODY, now=NOW)
        disable_account(identity, first.principal.id, now=NOW)

        purge_deactivated(identity, now=NOW + 400 * 86400)

        with identity.store.reading() as view:
            assert view.account_of_external(_ISSUER, "sub-ada") is None


class TestGroups:
    def test_a_mapped_group_of_the_claim_puts_the_account_in_the_local_group(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        modellers = create_group(identity, name="modellers", scope="deployment")
        mapping = GroupMapping({"architects": "modellers"})

        logged_in = sign_in(identity, _ada(groups=frozenset({"architects", "everyone"})), mapping, now=NOW)

        assert _groups(identity, logged_in.principal.id) == {modellers.id}

    def test_leaving_the_group_at_the_provider_ends_the_membership_at_the_next_login(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        create_group(identity, name="modellers", scope="deployment")
        mapping = GroupMapping({"architects": "modellers"})
        first = sign_in(identity, _ada(groups=frozenset({"architects"})), mapping, now=NOW)

        sign_in(identity, _ada(groups=frozenset()), mapping, now=NOW + 60)

        assert _groups(identity, first.principal.id) == frozenset()

    def test_a_membership_an_administrator_made_here_is_not_the_providers_to_end(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        reviewers = create_group(identity, name="reviewers", scope="deployment")
        mapping = GroupMapping({"architects": "reviewers"})
        first = sign_in(identity, _ada(), mapping, now=NOW)
        add_member(identity, reviewers.id, first.principal.id, now=NOW)

        sign_in(identity, _ada(groups=frozenset()), mapping, now=NOW + 60)

        assert _groups(identity, first.principal.id) == {reviewers.id}

    def test_an_engagements_group_is_meant_only_for_the_engagement_served(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        ours = create_group(identity, name="team", scope="engagement", engagement="ENG-A")
        create_group(identity, name="team", scope="engagement", engagement="ENG-B")

        logged_in = sign_in(
            identity, _ada(groups=frozenset({"t"})), GroupMapping({"t": "team"}, engagement="ENG-A"), now=NOW,
        )

        assert _groups(identity, logged_in.principal.id) == {ours.id}

    def _owning_group(self, identity) -> str:  # type: ignore[no-untyped-def]
        owners = create_group(identity, name="platform-owners", scope="deployment")
        with identity.store.writing() as change:
            held = RoleAssignment("group", owners.id, SYSTEM_ADMINISTRATOR, DEPLOYMENT)
            change.put_assignment(held, actor="t", at=NOW)
        return owners.id

    def test_a_group_that_makes_owners_is_not_entered_through_the_provider_unless_the_deployment_said_so(
        self, tmp_path: Path,
    ) -> None:
        identity = identity_in(tmp_path)
        self._owning_group(identity)
        claim = _ada(groups=frozenset({"admins"}))

        logged_in = sign_in(identity, claim, GroupMapping({"admins": "platform-owners"}), now=NOW)

        with identity.store.reading() as view:
            assert not is_system_administrator(view, logged_in.principal.id, NOW)

    def test_and_is_where_it_did(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        self._owning_group(identity)
        mapping = GroupMapping({"admins": "platform-owners"}, may_grant_system_administration=True)

        logged_in = sign_in(identity, _ada(groups=frozenset({"admins"})), mapping, now=NOW)

        with identity.store.reading() as view:
            assert is_system_administrator(view, logged_in.principal.id, NOW)

    def test_the_last_owner_is_not_removed_by_a_claim_that_no_longer_lists_the_group(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        self._owning_group(identity)
        mapping = GroupMapping({"admins": "platform-owners"}, may_grant_system_administration=True)
        first = sign_in(identity, _ada(groups=frozenset({"admins"})), mapping, now=NOW)

        sign_in(identity, _ada(groups=frozenset()), mapping, now=NOW + 60)

        with identity.store.reading() as view:
            assert is_system_administrator(view, first.principal.id, NOW + 60)


class TestBreakGlass:
    """[8.1] With passwords kept for break-glass administrators only, they log in whatever the provider does."""

    def test_only_the_named_logins_get_in_with_a_password(self, tmp_path: Path) -> None:
        from dataclasses import replace

        identity = replace(identity_in(tmp_path), password_logins=frozenset({"owner"}))
        account(identity, "owner", administrator=True)
        account(identity, "ada")

        assert isinstance(log_in(identity, login="Owner", password=PASSWORD, now=NOW), LoggedIn)
        assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW), LoginRefused)

    def test_a_refused_password_login_costs_what_a_wrong_password_costs(self, tmp_path: Path) -> None:
        from dataclasses import replace

        identity = replace(identity_in(tmp_path), password_logins=frozenset({"owner"}))
        account(identity, "ada")
        before = identity.hasher.verifications  # type: ignore[attr-defined]

        log_in(identity, login="ada", password=PASSWORD, now=NOW)

        assert identity.hasher.verifications == before + 1  # type: ignore[attr-defined]

    def test_everyone_gets_in_with_a_password_where_nothing_is_configured(self, tmp_path: Path) -> None:
        identity = identity_in(tmp_path)
        account(identity, "ada")

        assert isinstance(log_in(identity, login="ada", password=PASSWORD, now=NOW), LoggedIn)


def test_the_owner_assignment_helper_these_tests_rely_on_names_the_deployment() -> None:
    assert owner_assignment(PrincipalId("acc_1")).resource == DEPLOYMENT
