"""Every login is one entry in the backend log, whatever came of it. [ASVS 16.3.1; R7]

By password, through single sign-on and through a password link: the account (or `unknown`), the client
address the authentication layer observed, the method, the result and a refusal's reason. Never the
password, and never what was typed for a login no account answers to.

Old behaviour: no login was logged. Failures were counted for throttling and the count was cleared on a
success; the decision log records authorization only.
"""

from __future__ import annotations

import html
import logging
import re
from pathlib import Path

import pytest

from src.application.identity.context import IdentityPeriods
from src.application.identity.password_links import issue_link
from src.infrastructure.identity import login_log
from tests.support.access_fixtures import OFFICE_ADDRESS, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, PASSWORD, account
from tests.support.identity_provider import TestProvider

_WRONG = "a wrong password typed here"
_NEW_PASSWORD = "twelve quiet barges at noon"
_LOGGER = login_log.__name__


def _entries(caplog: pytest.LogCaptureFixture) -> list[tuple[int, str]]:
    return [(record.levelno, record.getMessage()) for record in caplog.records if record.name == _LOGGER]


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path)


class TestByPassword:
    def test_a_success_names_the_account_the_client_and_the_method(
        self, served: ServedAccounts, caplog: pytest.LogCaptureFixture,
    ) -> None:
        ada = account(served.identity, "ada")
        caplog.set_level(logging.INFO, logger=_LOGGER)

        assert served.log_in(served.client(), "ada").status_code == 200

        assert _entries(caplog) == [
            (logging.INFO, f"Login succeeded: method=password account={ada.id} client={OFFICE_ADDRESS}"),
        ]

    def test_a_wrong_password_names_the_account_and_the_reason_and_not_the_password(
        self, served: ServedAccounts, caplog: pytest.LogCaptureFixture,
    ) -> None:
        ada = account(served.identity, "ada")
        caplog.set_level(logging.INFO, logger=_LOGGER)

        assert served.log_in(served.client(), "ada", _WRONG).status_code == 401

        assert _entries(caplog) == [(
            logging.WARNING,
            f"Login refused: method=password account={ada.id} client={OFFICE_ADDRESS} reason=wrong_password",
        )]
        assert _WRONG not in caplog.text

    def test_a_login_no_account_answers_to_is_logged_as_unknown_and_what_was_typed_is_not(
        self, served: ServedAccounts, caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.INFO, logger=_LOGGER)
        typed = "my-password-in-the-name-field"

        assert served.log_in(served.client(), typed, _WRONG).status_code == 401

        assert _entries(caplog) == [(
            logging.WARNING,
            f"Login refused: method=password account=unknown client={OFFICE_ADDRESS} reason=unknown_account",
        )]
        assert typed not in caplog.text and _WRONG not in caplog.text

    def test_a_locked_account_is_logged_as_locked(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture,
    ) -> None:
        served = serving_accounts(tmp_path, periods=IdentityPeriods(login_failure_limit=2))
        ada = account(served.identity, "ada")
        for _ in range(2):
            served.log_in(served.client(), "ada", _WRONG)
        caplog.set_level(logging.INFO, logger=_LOGGER)

        assert served.log_in(served.client(), "ada", PASSWORD).status_code == 401

        assert _entries(caplog)[-1][1].endswith(f"account={ada.id} client={OFFICE_ADDRESS} reason=locked")


class TestThroughSingleSignOn:
    def test_a_success_and_a_refusal_are_each_one_entry(
        self, tmp_path: Path, caplog: pytest.LogCaptureFixture,
    ) -> None:
        provider = TestProvider()
        served = serving_accounts(tmp_path, provider=provider)
        browser = served.client()
        caplog.set_level(logging.INFO, logger=_LOGGER)

        page = browser.get("/api/access/sso/login")
        found = re.search(r'http-equiv="refresh" content="0;url=([^"]+)"', page.text)
        assert found is not None, page.text
        browser.get(provider.authorize(html.unescape(found.group(1)), preferred_username="ada", email="ada@x.org"))
        replayed = browser.get("/api/access/sso/callback", params={"state": "never-sent", "code": "x"})

        assert replayed.status_code == 200
        (succeeded, refused) = _entries(caplog)
        assert succeeded[0] == logging.INFO
        assert succeeded[1].startswith("Login succeeded: method=single-sign-on account=usr_")
        assert succeeded[1].endswith(f"client={OFFICE_ADDRESS}")
        assert refused[0] == logging.WARNING
        assert refused[1].startswith(
            f"Login refused: method=single-sign-on account=unknown client={OFFICE_ADDRESS} "
            "reason=provider_answer_refused detail=",
        )


class TestThroughAPasswordLink:
    def test_a_redeemed_link_and_an_unusable_one_are_each_one_entry(
        self, served: ServedAccounts, caplog: pytest.LogCaptureFixture,
    ) -> None:
        ada = account(served.identity, "ada")
        issued = issue_link(served.identity, ada.id, by="test", now=NOW)
        caplog.set_level(logging.INFO, logger=_LOGGER)

        def redeemed(secret: str) -> int:
            answer = served.client().put(
                "/api/access/password-link", json={"link": secret, "password": _NEW_PASSWORD},
                headers=served.page_headers,
            )
            return answer.status_code

        assert redeemed(issued.secret) == 204
        assert redeemed(issued.secret) == 404

        assert _entries(caplog) == [
            (logging.INFO, f"Login succeeded: method=password-link account={ada.id} client={OFFICE_ADDRESS}"),
            (
                logging.WARNING,
                f"Login refused: method=password-link account=unknown client={OFFICE_ADDRESS} reason=link_unusable",
            ),
        ]
        assert _NEW_PASSWORD not in caplog.text and issued.secret not in caplog.text
