"""A deployment's own policies take effect only through activation, and activation refuses what would
lock owners out, what fails to evaluate, and — after an upgrade — what would widen by itself.
[3.4, 3.4a, 3.7a, 3.7b; C6, C7, C8, SC07, SC08, SC10, SC26]
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest

from src.application.access.activation import (
    AWAITING_REACTIVATION,
    Activation,
    ActivePolicySet,
    PolicyEngine,
    PolicySetInvalid,
)
from src.application.access.authorization import AccessRequest, Denied, PolicyAnswer, PrincipalFacts
from src.application.access.default_policies import ADMIN, READER, ROLES, WRITER
from src.application.access.scope_mask import Cell, MaskAction, MaskCache
from src.application.operations import CATALOG
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential
from src.domain.operation_resource import RepositoryResource
from src.infrastructure.access.cedar_authorizer import CedarAuthorizer
from src.infrastructure.access.sqlite_policy_activations import SqlitePolicyActivations
from src.infrastructure.identity.deployment import _resume_the_policy_set
from src.infrastructure.identity.runtime import AccessRuntime
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_POLICY_SET = "/admin/api/access/policy-set"
_DIAGRAMS = Cell(ENGAGEMENT, None, "diagram")
_ENTITIES = Cell(ENGAGEMENT, None, "entity")

_NO_DIAGRAM_WRITES = '''
@id("diagrams-are-read-only")
forbid(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
'''
_EVERYONE_WRITES_DIAGRAMS = '''
@id("diagrams-are-everyones")
permit(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
'''
_LOCKS_OWNERS_OUT = '''
@id("nobody-administers")
forbid(principal, action in Action::"administer", resource);
'''
_ERRORS = '''
@id("forbid-that-errors")
forbid(principal, action, resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram"
       && 9223372036854775807 + (if resource.type == "" then 1 else 2) > 0 };
'''


def _session(served: ServedAccounts, login: str, *, role: str | None, administrator: bool = False) -> Any:
    account(served.identity, login, role=role, administrator=administrator)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _put(browser: Any, served: ServedAccounts, policies: str) -> Any:
    return browser.put(_POLICY_SET, json={"policies": policies}, headers=served.page_headers)


class TestWhoWritesPolicies:
    def test_a_system_administrator_activates_a_set_and_it_decides_the_next_request(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        writer = _session(served, "ada", role=WRITER)
        assert writer.post("/api/diagrams", json={}, headers=served.page_headers).status_code != 403

        activated = _put(owner, served, _NO_DIAGRAM_WRITES)

        assert activated.status_code == 200
        assert activated.json()["policies"] == _NO_DIAGRAM_WRITES
        assert writer.post("/api/diagrams", json={}, headers=served.page_headers).status_code == 403
        assert writer.post("/api/entities", json={}, headers=served.page_headers).status_code != 403

    def test_an_owners_forbid_overrides_the_permit_of_a_role_assignment(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        ada = account(served.identity, "ada", role=ADMIN)
        _put(owner, served, _NO_DIAGRAM_WRITES)

        mask = served.access.mask_of(Principal(ada.id, SessionCredential("ses_1")))

        assert mask.permits("read", _DIAGRAMS) and not mask.permits("write", _DIAGRAMS)

    @pytest.mark.parametrize("method", ["get", "put"])
    def test_an_admin_of_the_engagement_neither_reads_nor_authors_the_policy_set(
        self, tmp_path: Path, method: str,
    ) -> None:
        served = serving_accounts(tmp_path)
        admin = _session(served, "admin", role=ADMIN)

        refused = admin.get(_POLICY_SET) if method == "get" else _put(admin, served, "")

        assert refused.status_code == 403
        assert served.access.authorizer.policies == ""

    def test_the_set_in_force_is_read_with_who_activated_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        owner_id = owner.get("/api/access/me").json()["principal"]["id"]
        _put(owner, served, _NO_DIAGRAM_WRITES)

        read = owner.get(_POLICY_SET).json()

        assert (read["policies"], read["activated_by"]) == (_NO_DIAGRAM_WRITES, owner_id)
        assert read["awaiting_reactivation"] == []


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
class TestWhatActivationRefuses:
    def test_a_set_that_would_deny_owners_administration_is_refused_and_does_not_take_effect(
        self, tmp_path: Path,
    ) -> None:
        """[3.4a]"""
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)

        refused = _put(owner, served, _LOCKS_OWNERS_OUT)

        assert refused.status_code == 422
        reasons = [error["message"] for error in refused.json()["detail"]["details"]["field_errors"]]
        assert any("nobody-administers" in reason and "system administrator" in reason for reason in reasons)
        assert served.access.authorizer.policies == ""
        assert owner.get(_POLICY_SET).status_code == 200

    def test_a_set_with_a_policy_that_fails_to_evaluate_is_refused_naming_the_policy(self, tmp_path: Path) -> None:
        """[3.7b]"""
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)

        refused = _put(owner, served, _ERRORS)

        assert refused.status_code == 422
        assert any(
            "forbid-that-errors" in error["message"] for error in refused.json()["detail"]["details"]["field_errors"]
        )
        assert served.access.authorizer.policies == ""

    def test_a_set_that_does_not_validate_against_the_schema_is_refused(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)

        refused = _put(owner, served, 'permit(principal, action == Action::"no_such_operation", resource);')

        assert refused.status_code == 422

    def test_with_no_usable_set_owners_still_administer_and_nobody_else_does_anything(self, tmp_path: Path) -> None:
        """[3.4a] The administrator floor is outside the policy language: it needs no set at all."""
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        writer = _session(served, "ada", role=WRITER)
        from src.application.access.activation import NoPolicySet

        served.access.authorizer._engine = NoPolicySet()

        assert owner.get(_POLICY_SET).status_code == 200
        assert _put(owner, served, "").status_code == 200, "and from there they activate one"
        assert writer.get("/api/entities").status_code != 403


class _AnotherEngineVersion:
    """The real engine as a later version of itself, answering one cell differently."""

    def __init__(self, policies: str, *, permits: frozenset[tuple[Cell, MaskAction]] = frozenset(),
                 denies: frozenset[tuple[Cell, MaskAction]] = frozenset(), changed: str = "engine_version") -> None:
        self._engine = CedarAuthorizer(deployment_policies=policies)
        self._permits, self._denies = permits, denies
        self.activation = replace(self._engine.activation, **{changed: "next"})
        self.activation_id = self.activation.id

    def answer(self, request: AccessRequest) -> PolicyAnswer:
        return self._engine.answer(request)

    def answer_cells(
        self, principal_id: PrincipalId, facts: PrincipalFacts, cells: Sequence[Cell],
    ) -> Mapping[tuple[Cell, MaskAction], PolicyAnswer]:
        answers = dict(self._engine.answer_cells(principal_id, facts, cells))
        for pair in answers:
            if pair in self._permits and not facts.system_administrator and facts.grants:
                answers[pair] = PolicyAnswer(True, ("engine-change",))
            if pair in self._denies:
                answers[pair] = PolicyAnswer(False, ("engine-change",))
        return answers


def _restarted(served: ServedAccounts, tmp_path: Path, build: Any) -> AccessRuntime:
    """The same deployment started again, with `build` as its engine."""
    activations = SqlitePolicyActivations(tmp_path / "identity" / "access-policies.sqlite3")
    access = replace(served.access, authorizer=ActivePolicySet(build, activations=activations), masks=MaskCache())
    _resume_the_policy_set(access)
    return access


def _cedar(policies: str) -> PolicyEngine:
    return CedarAuthorizer(deployment_policies=policies)


def _notices(access: AccessRuntime) -> list[str]:
    with access.accounts.store.writing() as change:
        return [notice.detail for notice in change.notices_unseen_by(PrincipalId("nobody"))]


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
class TestAChangeNoPersonMadeCannotWiden:
    """[3.7a] The same policies under another engine or schema are asked the same questions again."""

    def _activated(self, tmp_path: Path) -> tuple[ServedAccounts, Principal]:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=READER)
        first = _restarted(served, tmp_path, _cedar)
        first.activate(_NO_DIAGRAM_WRITES, by="owner")
        return served, Principal(ada.id, SessionCredential("ses_1"))

    def test_a_restart_under_the_same_engine_holds_nothing_back_and_tells_nobody(self, tmp_path: Path) -> None:
        served, ada = self._activated(tmp_path)

        again = _restarted(served, tmp_path, _cedar)

        assert again.authorizer.policies == _NO_DIAGRAM_WRITES
        assert again.authorizer.awaiting == frozenset()
        assert _notices(again) == []

    @pytest.mark.parametrize("changed", ["engine_version", "schema_digest"])
    def test_a_cell_the_change_widens_stays_denied_and_owners_are_told(self, tmp_path: Path, changed: str) -> None:
        served, ada = self._activated(tmp_path)
        widened = frozenset({(_ENTITIES, "write")})

        after = _restarted(
            served, tmp_path, lambda policies: _AnotherEngineVersion(policies, permits=widened, changed=changed),
        )

        assert after.authorizer.awaiting == widened
        assert not after.mask_of(ada).permits("write", _ENTITIES)
        assert after.mask_of(ada).permits("read", _ENTITIES), "what it permitted before, it still permits"
        assert any("activates the policy set again" in notice for notice in _notices(after))

    def test_the_held_back_cell_is_denied_at_the_enforcement_point_too(self, tmp_path: Path) -> None:
        served, ada = self._activated(tmp_path)
        widened = frozenset({(_ENTITIES, "read")})
        after = _restarted(served, tmp_path, lambda policies: _AnotherEngineVersion(policies, denies=frozenset()))
        after.authorizer._awaiting = widened

        decision = after.would_permit(
            ada, CATALOG.by_id["entities_list_entities"], lambda: RepositoryResource("engagement", kind="entity"),
        )

        assert isinstance(decision, Denied)
        assert decision.determining == (AWAITING_REACTIVATION,)

    def test_a_narrowing_change_applies_at_once_and_tells_nobody(self, tmp_path: Path) -> None:
        served, ada = self._activated(tmp_path)
        narrowed = frozenset({(_ENTITIES, "read")})

        after = _restarted(served, tmp_path, lambda policies: _AnotherEngineVersion(policies, denies=narrowed))

        assert not after.mask_of(ada).permits("read", _ENTITIES)
        assert after.authorizer.awaiting == frozenset()
        assert _notices(after) == []

    def test_what_is_held_back_survives_a_further_restart_until_an_owner_activates_again(
        self, tmp_path: Path,
    ) -> None:
        served, ada = self._activated(tmp_path)
        widened = frozenset({(_ENTITIES, "write")})

        def build(policies: str) -> PolicyEngine:
            return _AnotherEngineVersion(policies, permits=widened)

        _restarted(served, tmp_path, build)
        again = _restarted(served, tmp_path, build)
        held = again.authorizer.awaiting
        again.activate(_NO_DIAGRAM_WRITES, by="owner")

        assert held == widened
        assert again.authorizer.awaiting == frozenset()
        assert again.mask_of(ada).permits("write", _ENTITIES), "an owner accepted what the new engine answers"

    def test_a_stored_set_that_no_longer_validates_permits_nothing_and_owners_are_told(self, tmp_path: Path) -> None:
        served, ada = self._activated(tmp_path)

        def build(policies: str) -> PolicyEngine:
            if policies:
                raise PolicySetInvalid(["policy `diagrams-are-read-only` names an operation that no longer exists"])
            return _cedar(policies)

        after = _restarted(served, tmp_path, build)

        assert after.mask_of(ada).readable == frozenset()
        assert any("no longer valid" in notice for notice in _notices(after))

    def test_the_first_start_records_the_shipped_set_so_the_next_upgrade_has_a_baseline(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        activations = SqlitePolicyActivations(tmp_path / "identity" / "access-policies.sqlite3")

        _restarted(served, tmp_path, _cedar)

        record = activations.latest()
        assert record is not None
        assert (record.policies, record.by) == ("", "system")
        assert record.activation == Activation(
            record.activation.policy_digest, record.activation.schema_digest, record.activation.engine_version,
        )
        assert record.snapshot, "the grid snapshot is taken at activation"


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
class TestWhatAnOwnerIsShownBeforeActivating:
    """[6.3] Activation is a person's decision, taken on what it would change."""

    _PREVIEW = "/admin/api/access/policy-set/preview"

    def _preview(self, browser: Any, served: ServedAccounts, policies: str) -> Any:
        return browser.post(self._PREVIEW, json={"policies": policies}, headers=served.page_headers)

    def test_the_preview_names_who_would_lose_what_and_changes_nothing(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        ada = account(served.identity, "ada", role=WRITER)

        shown = self._preview(owner, served, _NO_DIAGRAM_WRITES).json()

        lost = {(change["subject"], change["kind"], change["action"]) for change in shown["lost"]}
        assert (f"account {ada.id}", "diagram", "write") in lost
        assert ("a writer of the engagement", "diagram", "write") in lost
        assert shown["gained"] == [] and shown["problems"] == []
        assert shown["lost_total"] == len(shown["lost"])
        assert served.access.authorizer.policies == "", "nothing is in force that was not before"

    def test_the_preview_names_a_cell_the_set_widens_and_changes_nothing(self, tmp_path: Path) -> None:
        """SC09: the preview lists what a set would give, not only what it would take away."""
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        grace = account(served.identity, "grace", role=READER)

        shown = self._preview(owner, served, _EVERYONE_WRITES_DIAGRAMS).json()

        gained = {(change["subject"], change["kind"], change["action"]) for change in shown["gained"]}
        assert (f"account {grace.id}", "diagram", "write") in gained
        assert shown["problems"] == []
        assert served.access.authorizer.policies == "", "nothing is in force that was not before"

    def test_a_set_that_could_not_be_activated_says_why_in_the_preview(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)

        shown = self._preview(owner, served, _LOCKS_OWNERS_OUT).json()

        assert any("nobody-administers" in problem for problem in shown["problems"])

    def test_activation_held_to_the_preview_goes_through_and_is_recorded_with_its_digest(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        account(served.identity, "ada", role=WRITER)
        digest = self._preview(owner, served, _NO_DIAGRAM_WRITES).json()["digest"]

        activated = owner.put(
            _POLICY_SET, json={"policies": _NO_DIAGRAM_WRITES, "expected_digest": digest}, headers=served.page_headers,
        )

        assert activated.status_code == 200
        log = served.access.decision_log
        assert log is not None
        recorded = [
            entry.determining for entry in log.decisions().items
            if entry.operation_id == "access_replace_policy_set" and entry.determining[0].startswith("mask-diff:")
        ]
        assert recorded and recorded[0][0] == f"mask-diff:{digest}"

    def test_activation_is_refused_when_it_would_no_longer_change_what_was_shown(self, tmp_path: Path) -> None:
        """Between the preview and the click someone was given a role: the owner decides again."""
        served = serving_accounts(tmp_path)
        owner = _session(served, "owner", role=None, administrator=True)
        digest = self._preview(owner, served, _NO_DIAGRAM_WRITES).json()["digest"]
        account(served.identity, "grace", role=WRITER)

        refused = owner.put(
            _POLICY_SET, json={"policies": _NO_DIAGRAM_WRITES, "expected_digest": digest}, headers=served.page_headers,
        )

        assert refused.status_code == 409
        assert served.access.authorizer.policies == ""

    def test_only_an_owner_previews(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        admin = _session(served, "admin", role=ADMIN)

        assert self._preview(admin, served, "").status_code == 403


class TestBackupAndRestore:
    """[6.4] The policy text and its activations are files beside the identity store, and come back with it."""

    def test_a_restored_directory_brings_back_the_set_that_was_in_force_and_its_history(
        self, tmp_path: Path,
    ) -> None:
        import shutil

        served = serving_accounts(tmp_path)
        account(served.identity, "ada", role=WRITER)
        running = _restarted(served, tmp_path, _cedar)
        running.activate(_NO_DIAGRAM_WRITES, by="owner")
        store = tmp_path / "identity" / "access-policies.sqlite3"
        backup = tmp_path / "backup.sqlite3"
        # A copy of the one file, taken while the deployment that wrote it still has it open.
        shutil.copy2(store, backup)

        later = _restarted(served, tmp_path, _cedar)
        later.activate("", by="owner")
        assert later.authorizer.policies == ""
        for leftover in store.parent.glob("access-policies.sqlite3*"):
            leftover.unlink()
        shutil.copy2(backup, store)

        restored = _restarted(served, tmp_path, _cedar)

        assert restored.authorizer.policies == _NO_DIAGRAM_WRITES
        record = restored.authorizer.record
        assert record is not None and record.by == "owner"
        assert SqlitePolicyActivations(store).count() == 2, "the first start's record and the owner's activation"


class TestADeploymentsOwnRoles:
    """Owner decision 2026-11-28: a deployment may define roles beside reader, writer and admin."""

    _REVIEWER = '''
    @id("role-reviewer")
    permit(principal in ?principal, action in Action::"read", resource in ?resource)
    when { resource is Collection && resource.kind == ArtifactKind::"document" };
    '''

    def _owner(self, served: ServedAccounts) -> Any:
        return _session(served, "owner", role=None, administrator=True)

    def test_a_role_the_policy_text_defines_can_be_given_and_gives_what_it_says(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner = self._owner(served)
        ada = account(served.identity, "ada", role=None)
        route = f"/admin/api/access/engagement-roles/account/{ada.id}/reviewer"
        before = owner.put(route, headers=served.page_headers)

        activated = _put(owner, served, self._REVIEWER)
        given = owner.put(route, headers=served.page_headers)

        assert (before.status_code, activated.status_code, given.status_code) == (422, 200, 204)
        assert activated.json()["roles"] == sorted((*ROLES, "reviewer"))
        mask = served.access.mask_of(Principal(ada.id, SessionCredential("ses_1")))
        assert mask.permits("read", Cell(ENGAGEMENT, None, "document"))
        assert not mask.permits("read", _ENTITIES) and not mask.permits("write", Cell(ENGAGEMENT, None, "document"))

    def test_taking_the_role_out_of_the_text_shows_in_the_preview_and_leaves_its_holders_with_nothing(
        self, tmp_path: Path,
    ) -> None:
        served = serving_accounts(tmp_path)
        owner = self._owner(served)
        ada = account(served.identity, "ada", role=None)
        _put(owner, served, self._REVIEWER)
        owner.put(f"/admin/api/access/engagement-roles/account/{ada.id}/reviewer", headers=served.page_headers)

        shown = owner.post(
            "/admin/api/access/policy-set/preview", json={"policies": ""}, headers=served.page_headers,
        ).json()
        _put(owner, served, "")

        lost = {(change["subject"], change["kind"]) for change in shown["lost"]}
        assert (f"account {ada.id}", "document") in lost
        mask = served.access.mask_of(Principal(ada.id, SessionCredential("ses_1")))
        assert not mask.permits("read", Cell(ENGAGEMENT, None, "document"))

    @pytest.mark.parametrize(("text", "said"), [
        ('@id("role-reader")\npermit(principal in ?principal, action, resource in ?resource);', "used more than once"),
        ('@id("role-blocker")\nforbid(principal in ?principal, action, resource in ?resource);', "not one"),
        ('@id("role-everywhere")\npermit(principal in ?principal, action in Action::"read", resource);', "not one"),
    ])
    def test_what_is_named_as_a_role_and_is_not_one_is_refused(self, tmp_path: Path, text: str, said: str) -> None:
        served = serving_accounts(tmp_path)

        refused = _put(self._owner(served), served, text)

        assert refused.status_code == 422
        assert any(said in error["message"] for error in refused.json()["detail"]["details"]["field_errors"])
