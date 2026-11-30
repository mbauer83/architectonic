"""How the deployment is configured to be reached, read back by a system administrator. [G9]

The page that explains why a login is refused from an address, or how long a session lasts, had to be
told by whoever wrote the settings. The answer is what the settings state — and none of what they keep
secret.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ADMIN
from tests.support.access_fixtures import CLIENT_SECRET, ORIGIN, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import PASSWORD, account
from tests.support.identity_provider import TestProvider

_DEPLOYMENT = "/admin/api/access/deployment"


def _as(served: ServedAccounts, login: str, **made: Any) -> Any:
    account(served.identity, login, **made)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def test_it_states_what_the_settings_state(tmp_path: Path) -> None:
    served = serving_accounts(
        tmp_path, client_networks=["10.20.0.0/16"], session_idle_minutes=15, session_absolute_hours=2,
    )
    olga = _as(served, "olga", administrator=True, role=None)

    answer = olga.get(_DEPLOYMENT)

    assert answer.status_code == 200, answer.text
    stated = answer.json()
    assert (stated["mode"], stated["transport"], stated["public_origin"]) == ("required", "http", ORIGIN)
    assert stated["client_networks"] == ["10.20.0.0/16"]
    assert (stated["session_idle_seconds"], stated["session_absolute_seconds"]) == (900, 7200)
    assert stated["password_login"] == "everyone"
    assert stated["mail_configured"] is False and stated["sso"] is None
    assert stated["initial_password_allowed"] is False


def test_it_says_whether_a_new_account_may_be_given_a_first_password(tmp_path: Path) -> None:
    """Owner decision 2026-11-30 (8): the new-account form offers a password only where it is allowed."""
    served = serving_accounts(tmp_path, initial_password="allowed")
    olga = _as(served, "olga", administrator=True, role=None)

    assert olga.get(_DEPLOYMENT).json()["initial_password_allowed"] is True


def test_it_names_the_identity_provider_and_none_of_its_secrets(tmp_path: Path) -> None:
    provider = TestProvider()
    served = serving_accounts(tmp_path, provider=provider)
    olga = _as(served, "olga", administrator=True, role=None)

    answer = olga.get(_DEPLOYMENT)

    assert answer.status_code == 200, answer.text
    assert answer.json()["sso"]["issuer"] == provider.issuer
    assert CLIENT_SECRET not in answer.text and PASSWORD not in answer.text


@pytest.mark.parametrize("role", [ADMIN])
def test_an_admin_of_an_engagement_does_not_read_it(tmp_path: Path, role: str) -> None:
    served = serving_accounts(tmp_path)
    erin = _as(served, "erin", role=role)

    assert erin.get(_DEPLOYMENT).status_code == 403
