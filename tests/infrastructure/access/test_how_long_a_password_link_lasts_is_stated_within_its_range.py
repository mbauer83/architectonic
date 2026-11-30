"""How long a link that sets a password stays usable is the deployment's setting until a system
administrator states another, within its range: a reset link from 5 minutes to 12 hours, an invitation from
1 hour to 7 days. Outside it the change is refused on its field with the range named, and nothing changes.
[DE.5, owner `03·4`]"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.identity.password_links import issue_link
from src.config.auth_settings import AuthSettingsInvalid, auth_settings_from
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_VALIDITY = "/admin/api/access/password-link-validity"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def _administrator(served: ServedAccounts) -> Any:
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _state(browser: Any, served: ServedAccounts, reset: int | None, invitation: int | None) -> Any:
    body = {"reset_minutes": reset, "invitation_hours": invitation}
    return browser.put(_VALIDITY, json=body, headers=served.page_headers)


def test_the_setting_holds_until_another_is_stated(served: ServedAccounts) -> None:
    olga = _administrator(served)

    read = olga.get(_VALIDITY).json()

    assert read == {
        "reset": {
            "unit": "minutes", "value": 60, "setting": 60, "minimum": 5, "maximum": 720,
            "changed_at": None, "changed_by": None,
        },
        "invitation": {
            "unit": "hours", "value": 72, "setting": 72, "minimum": 1, "maximum": 168,
            "changed_at": None, "changed_by": None,
        },
    }


def test_a_stated_validity_is_what_the_next_link_is_given(served: ServedAccounts) -> None:
    olga = _administrator(served)
    ada = account(served.identity, "ada")

    stated = _state(olga, served, 15, None)

    assert stated.status_code == 200, stated.text
    assert stated.json()["reset"]["value"] == 15 and stated.json()["reset"]["changed_by"] is not None
    assert stated.json()["invitation"]["value"] == 72, "null leaves the setting in force"
    issued = issue_link(served.identity, ada.id, kind="reset", by="test", now=NOW)
    assert issued.link.expires_at - NOW == 15 * 60


def test_null_goes_back_to_the_setting(served: ServedAccounts) -> None:
    olga = _administrator(served)
    assert _state(olga, served, 15, 24).status_code == 200

    back = _state(olga, served, None, None).json()

    assert (back["reset"]["value"], back["reset"]["changed_by"]) == (60, None)
    assert (back["invitation"]["value"], back["invitation"]["changed_by"]) == (72, None)


@pytest.mark.parametrize(("reset", "invitation", "field", "named"), [
    (4, None, "reset_minutes", "from 5 minutes to 12 hours"),
    (721, None, "reset_minutes", "from 5 minutes to 12 hours"),
    (None, 0, "invitation_hours", "from 1 hour to 7 days"),
    (None, 169, "invitation_hours", "from 1 hour to 7 days"),
])
def test_a_value_outside_its_range_is_refused_with_the_range_named(
    served: ServedAccounts, reset: int | None, invitation: int | None, field: str, named: str,
) -> None:
    olga = _administrator(served)

    refused = _state(olga, served, reset if reset is not None else 30, invitation)

    assert refused.status_code == 422, refused.text
    errors = refused.json()["detail"]["details"]["field_errors"]
    assert [error["field"] for error in errors] == [field] and named in errors[0]["message"]
    assert olga.get(_VALIDITY).json()["reset"]["value"] == 60, "the valid other value is not stated either"


def test_the_edges_of_each_range_are_accepted(served: ServedAccounts) -> None:
    olga = _administrator(served)

    assert _state(olga, served, 5, 1).status_code == 200
    assert _state(olga, served, 720, 168).status_code == 200


def test_it_is_a_system_administrators_to_read_and_state(served: ServedAccounts) -> None:
    account(served.identity, "ada")
    ada = served.client()
    served.log_in(ada, "ada")

    assert ada.get(_VALIDITY).status_code == 403
    assert _state(ada, served, 30, 24).status_code == 403


@pytest.mark.parametrize(("key", "value", "named"), [
    ("reset_minutes", 4, "from 5 minutes to 12 hours"),
    ("reset_minutes", 1440, "from 5 minutes to 12 hours"),
    ("invite_hours", 169, "from 1 hour to 7 days"),
])
def test_a_setting_outside_the_range_stops_the_start_naming_it(key: str, value: int, named: str) -> None:
    with pytest.raises(AuthSettingsInvalid, match=named):
        auth_settings_from({key: value})
