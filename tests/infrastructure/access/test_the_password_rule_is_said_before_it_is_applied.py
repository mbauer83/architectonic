"""The rule a new password is held to is in the access state, from the one place that defines it, so a
page can say it under the field before anything is typed — readable without signing in, because the page
that redeems a password link has nobody signed in. [SS.3]"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.identity.password_rule import MAXIMUM_LENGTH, MINIMUM_LENGTH, password_refusal
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


def test_the_state_says_the_lengths_the_server_holds_a_password_to(served: ServedAccounts) -> None:
    rule = served.client().get("/api/access/me").json()["password_rule"]

    assert rule == {"minimum_length": MINIMUM_LENGTH, "maximum_length": MAXIMUM_LENGTH}
    shortest, longest = "h" * (rule["minimum_length"] - 1) + "x", "h" * (rule["maximum_length"] - 1) + "x"
    assert password_refusal(shortest[1:], account_name="ada") is not None, "one shorter is refused"
    assert password_refusal(shortest, account_name="ada") is None
    assert password_refusal(longest, account_name="ada") is None
    assert password_refusal(longest + "y", account_name="ada") is not None, "one longer is refused"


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
