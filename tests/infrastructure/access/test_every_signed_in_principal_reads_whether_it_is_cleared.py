"""`/api/assurance/status` is read by every signed-in principal (owner, 2026-12-01, question 5 option a).

It says whether the store is present and locked, and whether the caller is cleared — no content — so the
GUI can tell an uncleared account to ask for clearance and hide the assurance pages, instead of meeting a
refusal. Everything else about the store stays behind clearance.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import READER
from src.domain.assurance.classification import TLP_GREEN
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path, transport="https", public_origin=HTTPS)


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def test_an_uncleared_account_reads_the_status_and_that_it_is_not_cleared(
    served: ServedAccounts, store: Any,
) -> None:
    account(served.identity, "cy", role=READER)
    cy = _browser(served, "cy")

    status = cy.get("/api/assurance/status")

    assert status.status_code == 200, status.text
    assert status.json()["cleared"] is False and status.json()["status"] == "unlocked"
    assert cy.get("/api/assurance/nodes").status_code == 403, "the content stays behind clearance"


def test_a_cleared_account_is_told_it_is_cleared(served: ServedAccounts, store: Any) -> None:
    cleared(served.identity, account(served.identity, "ada", role=READER), TLP_GREEN)

    assert _browser(served, "ada").get("/api/assurance/status").json()["cleared"] is True


def test_a_request_made_by_nobody_is_still_refused(served: ServedAccounts, store: Any) -> None:
    assert served.client(origin=HTTPS).get("/api/assurance/status").status_code == 401
