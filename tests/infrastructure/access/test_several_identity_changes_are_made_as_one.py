"""Several changes of identity made as one: all of them or none, and none the sender could not have made
alone. [G11]

The list is not an authority of its own. Its route asks only that the caller administers the engagement
addressed; every change in it is then decided as the operation its own route is.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.access.grants import current_grants
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_CHANGES = "/admin/api/access/changes"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _state(served: ServedAccounts) -> tuple[Any, ...]:
    with served.identity.store.reading() as view:
        return (
            view.meta().generation, current_grants(view, NOW), tuple(account.state for account in view.accounts()),
            len(served.identity.journal.entries()),
        )


def _role(kind: str, who: str, role: str, **more: Any) -> dict[str, Any]:
    return {"kind": kind, "subject_kind": "account", "subject_id": who, "role": role, **more}


def _sent(browser: Any, served: ServedAccounts, changes: list[dict[str, Any]], **asked: Any) -> Any:
    return browser.post(_CHANGES, json={"changes": changes}, params=asked or None, headers=served.page_headers)


def test_a_list_is_made_in_its_order_and_all_of_it(served: ServedAccounts) -> None:
    erin = _as(served, "erin", role=ADMIN)
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=None)
    team = erin.post(
        "/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=served.page_headers,
    ).json()["id"]

    made = _sent(erin, served, [
        _role("remove_role", ada.id, WRITER),
        _role("assign_role", ada.id, READER),
        _role("assign_role", ben.id, READER, expires_at=NOW + 86400 * 400),
        {"kind": "add_member", "group_id": team, "account_id": ben.id},
    ])

    assert made.status_code == 200 and made.json()["made"] == 4 and made.json()["would_change"] is None, made.text
    with served.identity.store.reading() as view:
        held = {(grant.subject_id, grant.role) for grant in current_grants(view, NOW)}
        assert {(ada.id, READER), (ben.id, READER)} <= held and (ada.id, WRITER) not in held
        assert [member.principal_id for member in view.members_of(team)] == [ben.id]


def test_one_that_is_refused_refuses_them_all_and_says_which(served: ServedAccounts) -> None:
    """The fourth names a role there is not. The three before it are not made, and nothing is in the
    revocation journal for the role the first would have taken away."""
    erin = _as(served, "erin", role=ADMIN)
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=None)
    before = _state(served)

    refused = _sent(erin, served, [
        _role("remove_role", ada.id, WRITER),
        _role("assign_role", ada.id, READER),
        _role("assign_role", ben.id, READER),
        _role("assign_role", ben.id, "emperor"),
    ])

    assert refused.status_code == 422, refused.text
    assert refused.json()["detail"]["message"].startswith("Change 4: ")
    assert _state(served) == before


def test_a_list_carries_nothing_its_sender_could_not_do_alone(served: ServedAccounts) -> None:
    """An admin of the engagement gives its roles. A role on the whole deployment and the disabling of an
    account are a system administrator's, in a list as at their own addresses."""
    erin = _as(served, "erin", role=ADMIN)
    olga = _as(served, "olga", administrator=True, role=None)
    ada = account(served.identity, "ada", role=None)
    before = _state(served)
    of_the_deployment = _role("assign_role", ada.id, WRITER, on="deployment")
    disabling = {"kind": "disable_account", "account_id": ada.id}

    for beyond_her in (of_the_deployment, disabling):
        refused = _sent(erin, served, [_role("assign_role", ada.id, READER), beyond_her])

        assert refused.status_code == 403, refused.text
        assert refused.json()["detail"]["message"].startswith("Change 2: ")
    assert _state(served) == before

    assert _sent(olga, served, [of_the_deployment, disabling]).status_code == 200


@pytest.mark.parametrize("role", [WRITER, READER])
def test_who_does_not_administer_the_engagement_sends_no_list(served: ServedAccounts, role: str) -> None:
    wes = _as(served, "wes", role=role)
    ada = account(served.identity, "ada", role=None)

    assert _sent(wes, served, [_role("assign_role", ada.id, READER)]).status_code == 403


def test_a_list_is_previewed_as_one_change_and_nothing_is_made(served: ServedAccounts) -> None:
    erin = _as(served, "erin", role=ADMIN)
    ada = account(served.identity, "ada", role=WRITER)
    ben = account(served.identity, "ben", role=None)
    before = _state(served)

    shown = _sent(erin, served, [
        _role("remove_role", ada.id, WRITER), _role("assign_role", ben.id, READER),
    ], preview="true")

    assert shown.status_code == 200, shown.text
    would = shown.json()["would_change"]
    assert shown.json()["made"] == 0
    assert ada.id in {entry["subject"] for entry in would["lost"]}
    assert ben.id in {entry["subject"] for entry in would["gained"]}
    assert _state(served) == before


def test_each_change_made_is_in_the_decision_log_as_the_operation_it_is(served: ServedAccounts) -> None:
    erin = _as(served, "erin", role=ADMIN)
    olga = _as(served, "olga", administrator=True, role=None)
    ada = account(served.identity, "ada", role=WRITER)

    assert _sent(erin, served, [
        _role("remove_role", ada.id, WRITER), _role("assign_role", ada.id, READER),
    ]).status_code == 200

    logged = [entry["operation_id"] for entry in olga.get("/admin/api/access/decisions").json()["items"]]
    for operation in ("access_remove_engagement_role", "access_assign_engagement_role", "access_make_identity_changes"):
        assert operation in logged, operation


@pytest.mark.parametrize("changes", [[], [{"kind": "promote", "account_id": "usr_1"}], [{"kind": "add_member"}]])
def test_what_is_not_a_list_of_changes_is_refused(served: ServedAccounts, changes: list[dict[str, Any]]) -> None:
    erin = _as(served, "erin", role=ADMIN)

    assert _sent(erin, served, changes).status_code == 422
    assert ENGAGEMENT


def test_every_change_of_one_list_shares_its_batch_in_the_history(served: ServedAccounts) -> None:
    """Owner decision 2026-11-30 (5): the change history says which changes were made together."""
    erin = _as(served, "erin", role=ADMIN)
    ada = account(served.identity, "ada", role=WRITER)
    team = erin.post(
        "/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=served.page_headers,
    ).json()["id"]
    alone = erin.put(
        f"/admin/api/access/groups/{team}/members/{ada.id}", headers=served.page_headers,
    )
    assert alone.status_code == 204, alone.text

    made = _sent(erin, served, [
        _role("assign_role", ada.id, READER), {"kind": "remove_member", "group_id": team, "account_id": ada.id},
    ]).json()

    rows = erin.get("/admin/api/access/changes").json()["items"]
    batched = [(row["kind"], row["batch"]) for row in rows if row["batch"] is not None]
    assert made["batch"] and sorted(batched) == [
        ("assignment-added", made["batch"]), ("membership-removed", made["batch"]),
    ]
    assert any(row["kind"] == "membership-added" and row["batch"] is None for row in rows), "made alone"
    assert all("batch" not in row["subject"] for row in rows)
