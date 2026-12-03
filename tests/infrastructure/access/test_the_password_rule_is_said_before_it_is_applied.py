"""The rule a new password is held to is in the access state, from the one place that defines it, so a
page can say it under the field before anything is typed — readable without signing in, because the page
that redeems a password link has nobody signed in. [SS.3]"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.identity.password_rule import (
    CONDITIONS,
    MAXIMUM_LENGTH,
    MINIMUM_LENGTH,
    PasswordContext,
    password_refusal,
)
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import PASSWORD, account


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def test_the_state_says_the_lengths_the_server_holds_a_password_to(served: ServedAccounts) -> None:
    rule = served.client().get("/api/access/me").json()["password_rule"]

    assert rule == {"minimum_length": MINIMUM_LENGTH, "maximum_length": MAXIMUM_LENGTH, "conditions": list(CONDITIONS)}
    shortest, longest = "h" * (rule["minimum_length"] - 1) + "x", "h" * (rule["maximum_length"] - 1) + "x"
    assert password_refusal(shortest[1:], PasswordContext(login="ada")) is not None, "one shorter is refused"
    assert password_refusal(shortest, PasswordContext(login="ada")) is None
    assert password_refusal(longest, PasswordContext(login="ada")) is None
    assert password_refusal(longest + "y", PasswordContext(login="ada")) is not None, "one longer is refused"


def test_a_wrong_current_password_is_said_to_be_incorrect_on_its_field(served: ServedAccounts) -> None:
    account(served.identity, "ada")
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200

    refused = browser.put(
        "/api/access/password", json={"current": "not the password", "new": "a long enough new passphrase"},
        headers=served.page_headers,
    )

    assert refused.status_code == 422
    assert refused.json()["detail"]["details"]["field_errors"] == [
        {"field": "current", "message": "The current password is incorrect."},
    ]


def test_the_conditions_said_are_the_ones_a_refusal_applies(served: ServedAccounts) -> None:
    """Over the REST surface: a new password with the deployment's host name in it, and a common one, are
    refused on the password field in the words of the condition; both conditions were stated first."""
    conditions = served.client().get("/api/access/me").json()["password_rule"]["conditions"]
    account(served.identity, "ada")
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200

    def changed_to(new: str) -> tuple[str, str]:
        refused = browser.put(
            "/api/access/password", json={"current": PASSWORD, "new": new}, headers=served.page_headers,
        )
        assert refused.status_code == 422, refused.text
        (error,) = refused.json()["detail"]["details"]["field_errors"]
        return error["field"], error["message"]

    assert any("host name" in condition for condition in conditions)
    assert any("most common" in condition for condition in conditions)
    assert changed_to("seven grey herons at localhost") == (
        "password", "A password does not contain this site's host name.",
    )
    assert changed_to("1qaz2wsx3edc4rfv") == (
        "password", "This password is among the most common ones; choose another.",
    )
