"""The scope mask is the policy's answer over the whole grid for one principal, and it is never an answer
about a state the identity store has left. [3.7; SC11; FMEA G3-G5]

Each test names the way a cached mask could outlive the facts it was computed from, and shows it does not:
an expiry nobody wrote, a restore, a second credential of the same account, a computation a revocation
overtook, and a membership that ended.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import replace
from pathlib import Path

import pytest

from src.application.access.activation import ActivePolicySet, PolicyEngine
from src.application.access.authorization import PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import READER, WRITER
from src.application.access.grants import Grant
from src.application.access.scope_mask import ENTERPRISE, Cell, MaskAction, MaskCache, MaskKey, ScopeMask
from src.application.identity.accounts import add_member, create_group, remove_member
from src.application.identity.restoration import restore
from src.application.identity.roles import assign_role, remove_role
from src.domain.clock import frozen_now
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.identity.runtime import AccessRuntime
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts, with_the_policy_engine
from tests.support.identity_fixtures import NOW, account

_ENTITIES = Cell(ENGAGEMENT, None, "entity")
_BASELINE = Cell(ENTERPRISE, None, "entity")
_HERE = GrantScope(ENGAGEMENT)


class _Counting:
    """The real engine, counting the grids it is asked for and running `during` inside the first one."""

    def __init__(self, engine: PolicyEngine, during: Callable[[], None] | None = None) -> None:
        self._engine = engine
        self._during = during
        self.grids = 0
        self.activation = engine.activation
        self.activation_id = engine.activation_id
        self.answer = engine.answer

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[tuple[Cell, MaskAction], PolicyAnswer]:
        self.grids += 1
        answers = self._engine.answer_cells(principal_id, facts, cells)
        if self._during is not None and self.grids == 1:
            self._during()
        return answers


def _counted(access: AccessRuntime, during: Callable[[], None] | None = None) -> tuple[AccessRuntime, _Counting]:
    engine = _Counting(access.authorizer, during)
    return replace(access, authorizer=ActivePolicySet(lambda _policies: engine), masks=MaskCache()), engine


def _session(principal_id: PrincipalId) -> Principal:
    return Principal(principal_id, SessionCredential("ses_1"))


class TestWhatAMaskSays:
    def test_a_writer_reads_and_writes_the_engagement_and_only_reads_the_baseline(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)

        mask = served.access.mask_of(_session(ada.id))

        assert mask.permits("read", _ENTITIES) and mask.permits("write", _ENTITIES)
        assert mask.permits("read", _BASELINE) and not mask.permits("write", _BASELINE)

    def test_an_account_without_a_role_reaches_only_the_baseline(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=None)

        mask = served.access.mask_of(_session(ada.id))

        assert {cell.repository for cell in mask.readable} == {ENTERPRISE}
        assert mask.writable == frozenset()

    def test_a_role_on_a_space_reaches_that_space_and_not_the_engagement_around_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=None)
        assign_role(
            served.identity, Grant("account", ada.id, READER, GrantScope(ENGAGEMENT, "payments")), actor="t", now=NOW,
        )

        with frozen_now(NOW):
            mask = served.access.mask_of(_session(ada.id))

        assert mask.permits("read", Cell(ENGAGEMENT, "payments", "diagram"))
        assert not mask.permits("read", _ENTITIES)

    def test_the_local_owner_of_a_backend_without_accounts_reaches_every_cell(self) -> None:
        from src.domain.identity.principal import LOCAL_USER
        from src.infrastructure.identity.runtime import single_user_access

        mask = single_user_access().mask_of(LOCAL_USER)

        assert mask.readable == mask.writable != frozenset()

    def test_a_second_request_in_the_same_state_asks_the_engine_nothing(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        access, engine = _counted(served.access)

        first, second = access.mask_of(_session(ada.id)), access.mask_of(_session(ada.id))

        assert (engine.grids, first) == (1, second)


@pytest.mark.verifies("REQ@1796315253.Dpts26c")
class TestItNeverAnswersForAStateTheStoreHasLeft:
    def test_a_an_assignment_that_expires_with_no_write_is_gone_a_second_later(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=None)
        assign_role(
            served.identity, Grant("account", ada.id, WRITER, _HERE, expires_at=NOW + 1), actor="t", now=NOW,
        )
        access, engine = _counted(served.access)

        with frozen_now(NOW):
            before = access.mask_of(_session(ada.id))
        with frozen_now(NOW + 2):
            after = access.mask_of(_session(ada.id))

        assert before.permits("write", _ENTITIES) and before.valid_until == NOW + 1
        assert not after.permits("read", _ENTITIES)
        assert before.key == after.key, "nothing was written: only the clock moved"
        assert engine.grids == 2

    def test_b_after_a_restore_the_mask_of_the_store_before_it_is_not_served(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        access, engine = _counted(served.access)
        before = access.mask_of(_session(ada.id))

        restore(served.identity, by="operator", now=NOW)
        after = access.mask_of(_session(ada.id))

        assert after.key.epoch != before.key.epoch
        assert engine.grids == 2
        assert len(access.masks) == 1, "the mask of the store before the restore is not kept"

    @pytest.mark.verifies("REQ@1796315253.I4iSI0v")
    def test_c_a_session_and_a_read_only_token_of_one_account_get_different_masks(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)
        token = Principal(ada.id, TokenCredential("tok_1", "ci", TokenScope(frozenset({ENGAGEMENT}))))

        by_session, by_token = served.access.mask_of(_session(ada.id)), served.access.mask_of(token)

        assert by_session.key != by_token.key
        assert by_session.permits("write", _ENTITIES)
        assert by_token.permits("read", _ENTITIES) and by_token.writable == frozenset()

    def test_c_a_token_for_another_engagement_reaches_nothing_here(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)
        token = Principal(ada.id, TokenCredential("tok_1", "ci", TokenScope(frozenset({"ENG-B"}), write=True)))

        mask = served.access.mask_of(token)

        assert (mask.readable, mask.writable) == (frozenset(), frozenset())

    def test_d_a_computation_a_revocation_overtakes_does_not_answer_the_next_request(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)
        grant = Grant("account", ada.id, WRITER, _HERE)
        access, engine = _counted(
            served.access, during=lambda: remove_role(served.identity, grant, actor="t", now=NOW),
        )

        overtaken = access.mask_of(_session(ada.id))
        after = access.mask_of(_session(ada.id))

        assert overtaken.permits("write", _ENTITIES), "it was computed from the state before the revocation"
        assert not after.permits("read", _ENTITIES)
        assert after.key.generation > overtaken.key.generation
        assert engine.grids == 2

    @pytest.mark.verifies("REQ@1796315253.eyGgboa")
    def test_e_a_membership_that_is_removed_narrows_the_next_request(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=None)
        team = create_group(served.identity, name="team", scope="engagement", engagement=ENGAGEMENT)
        add_member(served.identity, team.id, ada.id, now=NOW)
        assign_role(served.identity, Grant("group", team.id, READER, _HERE), actor="t", now=NOW)
        before = served.access.mask_of(_session(ada.id))

        remove_member(served.identity, team.id, ada.id, now=NOW)
        after = served.access.mask_of(_session(ada.id))

        assert before.permits("read", _ENTITIES)
        assert not after.permits("read", _ENTITIES)

    def test_a_mask_computed_from_an_earlier_generation_is_not_stored_over_a_later_one(self) -> None:
        def mask(generation: int) -> ScopeMask:
            key = MaskKey(ENGAGEMENT, PrincipalId("acc_1"), "session", "activation", "epoch", generation)
            return ScopeMask(key, frozenset(), frozenset())

        cache = MaskCache()
        cache.put(mask(7))
        cache.put(mask(6))

        assert cache.get(mask(6).key, NOW) is None
        assert cache.get(mask(7).key, NOW) is not None


@pytest.mark.verifies("REQ@1796315253.Dpts26c")
class TestAnEvaluationErrorDenies:
    """[3.7b] Cedar skips a policy whose evaluation fails, a `forbid` included."""

    _ERRORING_FORBID = '''
    @id("forbid-that-errors")
    forbid(principal, action, resource)
    when { resource is Collection && resource.kind == ArtifactKind::"diagram"
           && 9223372036854775807 + (if resource.type == "" then 1 else 2) > 0 };
    '''

    def test_the_cells_it_errors_on_are_denied_and_the_mask_names_the_policy(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, deployment_policies=self._ERRORING_FORBID)
        ada = account(served.identity, "ada", role=WRITER)

        mask = served.access.mask_of(_session(ada.id))

        assert not mask.permits("read", Cell(ENGAGEMENT, None, "diagram"))
        assert not mask.permits("write", Cell(ENGAGEMENT, None, "diagram"))
        assert mask.permits("read", _ENTITIES), "a cell the policy does not error on keeps its answer"
        assert any("forbid-that-errors" in error for error in mask.errors)

    def test_a_different_policy_set_is_a_different_mask(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada")
        other = with_the_policy_engine(served.access, deployment_policies=self._ERRORING_FORBID)

        assert served.access.mask_of(_session(ada.id)).key != other.mask_of(_session(ada.id)).key


class TestWhatThePageIsTold:
    """`GET /api/access/me` carries the mask, so a page hides and disables by the answer the server gives."""

    def test_a_reader_is_told_what_they_read_and_that_they_write_nothing(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        account(served.identity, "ada", role=READER)
        browser = served.client()
        served.log_in(browser, "ada")

        mask = browser.get("/api/access/me").json()["mask"]

        here = [cell for cell in mask["cells"] if cell["repository"] == ENGAGEMENT]
        assert here and all(cell["read"] and not cell["write"] for cell in here)
        assert {cell["kind"] for cell in here} >= {"entity", "diagram", "document"}

    def test_nobody_logged_in_is_told_no_mask(self, tmp_path: Path) -> None:
        assert serving_accounts(tmp_path).client().get("/api/access/me").json()["mask"] is None

    def test_its_version_changes_when_a_role_is_taken_away(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=READER)
        browser = served.client()
        served.log_in(browser, "ada")
        before = browser.get("/api/access/me").json()["mask"]

        remove_role(served.identity, Grant("account", ada.id, READER, _HERE), actor="t", now=NOW)
        after = browser.get("/api/access/me").json()["mask"]

        assert after["version"] != before["version"]
        assert not [cell for cell in after["cells"] if cell["repository"] == ENGAGEMENT]


class TestSpacesOfTheRegistry:
    """[4.1] The grid is drawn over the spaces the engagement declares, not only over those a grant names."""

    def test_a_reader_of_the_engagement_is_shown_each_declared_space(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, spaces=lambda: {"payments": {}, "platform": {}})
        ada = account(served.identity, "ada", role=READER)

        mask = served.access.mask_of(_session(ada.id))

        assert mask.permits("read", Cell(ENGAGEMENT, "payments", "entity"))
        assert mask.permits("read", Cell(ENGAGEMENT, "platform", "diagram"))
        assert not mask.permits("write", Cell(ENGAGEMENT, "payments", "entity"))

    def test_a_role_on_one_space_reaches_that_one_among_the_declared(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, spaces=lambda: {"payments": {}, "platform": {}})
        ada = account(served.identity, "ada", role=None)
        assign_role(
            served.identity, Grant("account", ada.id, WRITER, GrantScope(ENGAGEMENT, "payments")), actor="t", now=NOW,
        )

        with frozen_now(NOW):
            mask = served.access.mask_of(_session(ada.id))

        assert mask.permits("write", Cell(ENGAGEMENT, "payments", "entity"))
        assert not mask.permits("read", Cell(ENGAGEMENT, "platform", "entity"))
        assert not mask.permits("read", _ENTITIES), "nor what is in no space"

    def test_a_space_declared_in_the_repository_is_decided_at_the_next_request(self, tmp_path: Path) -> None:
        """No write to the identity store announces it: the registry is a file in the repository."""
        declared = {"payments"}
        served = serving_accounts(tmp_path, spaces=lambda: dict.fromkeys(declared, {}))
        ada = account(served.identity, "ada", role=READER)
        before = served.access.mask_of(_session(ada.id))

        declared.add("platform")
        after = served.access.mask_of(_session(ada.id))

        assert not before.permits("read", Cell(ENGAGEMENT, "platform", "entity"))
        assert after.permits("read", Cell(ENGAGEMENT, "platform", "entity"))
        assert after.key.version != before.key.version


class TestARoleIsGivenOnADeclaredSpace:
    def _owner(self, served, **spaces):  # type: ignore[no-untyped-def]
        account(served.identity, "owner", administrator=True, role=None)
        browser = served.client()
        assert served.log_in(browser, "owner").status_code == 200
        return browser

    def test_a_space_nobody_declared_is_refused_and_the_declared_ones_are_named(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, spaces=lambda: {"payments": {}})
        owner = self._owner(served)
        ada = account(served.identity, "ada", role=None)
        route = f"/admin/api/access/engagement-roles/account/{ada.id}/{READER}"

        refused = owner.put(route, params={"space": "paymnets"}, headers=served.page_headers)
        given = owner.put(route, params={"space": "payments"}, headers=served.page_headers)

        assert refused.status_code == 422
        assert "payments" in refused.json()["detail"]["message"]
        assert given.status_code == 204

    def test_a_role_on_a_space_that_was_since_removed_can_still_be_taken_away(self, tmp_path: Path) -> None:
        declared = {"payments"}
        served = serving_accounts(tmp_path, spaces=lambda: dict.fromkeys(declared, {}))
        owner = self._owner(served)
        ada = account(served.identity, "ada", role=None)
        route = f"/admin/api/access/engagement-roles/account/{ada.id}/{READER}"
        owner.put(route, params={"space": "payments"}, headers=served.page_headers)

        declared.clear()
        taken = owner.delete(route, params={"space": "payments"}, headers=served.page_headers)

        assert taken.status_code == 204
