"""The engagement a deployment serves is named only to someone who reads it. [E8]

`GET /api/access/me` answers before sign-in, for the login page. It named the served engagement to anybody,
and under `/e/<name>/` it named the engagement or nothing, so a stranger could test names, and an
engagement's name often names a client or a project. The sign-in page does not use it.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.identity_fixtures import ENGAGEMENT, account


@pytest.fixture
def served(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> ServedAccounts:
    monkeypatch.setattr(_served, "_engagements", {
        ENGAGEMENT: _served.ServedEngagement(ENGAGEMENT, repo=None, root=tmp_path),  # type: ignore[arg-type]
    })
    return serving_accounts(tmp_path)


def _named(browser: Any, prefix: str = "") -> object:
    return browser.get(f"{prefix}/api/access/me").json()["engagement"]


def test_nobody_is_told_its_name_at_the_plain_address(served: ServedAccounts) -> None:
    assert _named(served.client()) is None


def test_nobody_learns_whether_a_name_is_served(served: ServedAccounts) -> None:
    browser = served.client()

    assert _named(browser, f"/e/{ENGAGEMENT}") == _named(browser, "/e/NO-SUCH") is None


def test_a_reader_is_told_its_name(served: ServedAccounts) -> None:
    account(served.identity, "ada")
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200

    assert _named(browser) == ENGAGEMENT


def test_someone_who_reads_nothing_of_it_is_not_told(served: ServedAccounts) -> None:
    account(served.identity, "bob", role=None)
    browser = served.client()
    assert served.log_in(browser, "bob").status_code == 200

    assert _named(browser) is None
