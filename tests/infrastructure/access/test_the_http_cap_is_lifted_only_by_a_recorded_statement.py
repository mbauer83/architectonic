"""Over plain HTTP the assurance store stops at TLP:GREEN until a system administrator says otherwise (7.3).

Under `auth: required` with `transport: http`, a principal cleared to AMBER is not shown an AMBER node: the
transport caps what the store serves. That the deployment runs over plain HTTP at all — the risk it
accepted — does not lift the cap. A system administrator lifts it by stating a level, which is kept with who
stated it and when, and holds from the next request; stating none goes back to TLP:GREEN.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.domain.assurance.classification import TLP_AMBER, TLP_GREEN
from tests.support.access_fixtures import ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

_ADDRESS = "/admin/api/access/assurance-transport"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path, transport="http")


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _listed(browser: Any) -> set[str]:
    answer = browser.get("/api/assurance/nodes")
    assert answer.status_code == 200, answer.text
    return {item["node_id"] for item in answer.json()["items"]}


def _levels(store: Any) -> dict[str, str]:
    return {level: store.create_node("hazard", f"A {level} hazard", tlp=level) for level in (TLP_GREEN, TLP_AMBER)}


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
def test_over_http_an_amber_node_is_withheld_from_a_reader_cleared_to_amber(
    served: ServedAccounts, store: Any,
) -> None:
    """The deployment runs over plain HTTP — the accepted risk — and that alone lifts nothing."""
    nodes = _levels(store)
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER)

    assert served.access.serves_accounts_over_http
    assert _listed(_browser(served, "bo")) == {nodes[TLP_GREEN]}


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
def test_a_system_administrator_lifts_the_cap_and_the_statement_names_who_and_when(
    served: ServedAccounts, store: Any,
) -> None:
    nodes = _levels(store)
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER)
    olga = account(served.identity, "olga", administrator=True, role=None)
    admin = _browser(served, "olga")

    stated = admin.put(_ADDRESS, json={"level": TLP_AMBER}, headers=served.page_headers)

    assert stated.status_code == 200, stated.text
    record = stated.json()
    assert record["level"] == TLP_AMBER and record["default"] == TLP_GREEN and record["applies"] is True
    assert record["changed_by"] == olga.id and isinstance(record["changed_at"], int)
    assert admin.get(_ADDRESS).json() == record
    assert _listed(_browser(served, "bo")) == {nodes[TLP_GREEN], nodes[TLP_AMBER]}


@pytest.mark.verifies("REQ@1796315253.R7xzy8a")
def test_the_lift_stays_below_the_readers_own_clearance(served: ServedAccounts, store: Any) -> None:
    nodes = _levels(store)
    cleared(served.identity, account(served.identity, "ada"), TLP_GREEN)
    account(served.identity, "olga", administrator=True, role=None)

    _browser(served, "olga").put(_ADDRESS, json={"level": TLP_AMBER}, headers=served.page_headers)

    assert _listed(_browser(served, "ada")) == {nodes[TLP_GREEN]}


def test_stating_no_level_goes_back_to_green(served: ServedAccounts, store: Any) -> None:
    nodes = _levels(store)
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER)
    account(served.identity, "olga", administrator=True, role=None)
    admin = _browser(served, "olga")
    admin.put(_ADDRESS, json={"level": TLP_AMBER}, headers=served.page_headers)

    back = admin.put(_ADDRESS, json={"level": None}, headers=served.page_headers)

    assert back.status_code == 200
    assert back.json()["level"] == TLP_GREEN and back.json()["changed_by"] is None
    assert _listed(_browser(served, "bo")) == {nodes[TLP_GREEN]}


def test_only_a_system_administrator_states_it(served: ServedAccounts, store: Any) -> None:
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER, writes=True)

    refused = _browser(served, "bo").put(_ADDRESS, json={"level": TLP_AMBER}, headers=served.page_headers)

    assert refused.status_code == 403, refused.text
    with served.identity.store.reading() as view:
        assert view.assurance_transport_cap() is None


def test_a_level_outside_the_tlp_order_is_refused_on_its_field(served: ServedAccounts, store: Any) -> None:
    account(served.identity, "olga", administrator=True, role=None)

    refused = _browser(served, "olga").put(_ADDRESS, json={"level": "TLP:PURPLE"}, headers=served.page_headers)

    assert refused.status_code == 422, refused.text
    assert "level" in refused.text
    with served.identity.store.reading() as view:
        assert view.assurance_transport_cap() is None


def test_over_https_the_cap_does_not_apply(tmp_path: Path, store: Any) -> None:
    served = serving_accounts(tmp_path / "https", transport="https", public_origin="https://localhost:8000")
    nodes = _levels(store)
    cleared(served.identity, account(served.identity, "bo"), TLP_AMBER)
    browser = served.client(origin="https://localhost:8000")
    assert served.log_in(browser, "bo").status_code == 200

    assert _listed(browser) == {nodes[TLP_GREEN], nodes[TLP_AMBER]}
