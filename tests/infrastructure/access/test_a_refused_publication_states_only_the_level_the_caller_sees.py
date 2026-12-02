"""A refused GSN publication states no level above what its publisher may see.

Old behaviour: publishing an argument whose analysis holds a node above the publisher's clearance was refused
with `effective_tlp` computed over the whole analysis, so a publisher cleared to TLP:GREEN learned that the
analysis held TLP:AMBER content they may not read. Whether to publish is still decided over the whole analysis;
the refusal now states the level of what the publisher sees where that alone forbids publication, and no level
(`effective_tlp: null`) where only content outside their view does.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.domain.assurance.classification import TLP_AMBER, TLP_GREEN, TLP_RED
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import serving_the_store_at
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"


@pytest.fixture()
def store(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[Any]:
    class _Repository:
        def get_diagram(self, _diagram_id: str) -> object:
            return object()

    monkeypatch.setattr("src.infrastructure.rest.routers.state.get_repo", lambda: _Repository())
    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as opened:
        yield opened


@pytest.fixture()
def served(tmp_path: Path) -> Iterator[ServedAccounts]:
    _served.serve(_served.ServedEngagement(ENGAGEMENT, None, tmp_path / ENGAGEMENT))  # type: ignore[arg-type]
    yield serving_accounts(tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(ENGAGEMENT, None)])
    _served.serve_none()


def _argument(store: Any, withheld: str) -> str:
    """A GREEN analysis holding a GREEN goal and a node at `withheld`."""
    analysis = store.create_analysis("Pump case", "STPA", tlp=TLP_GREEN, engagement=ENGAGEMENT)
    store.create_node("loss", "A GREEN loss", tlp=TLP_GREEN, analysis_id=analysis, engagement=ENGAGEMENT)
    store.create_node("hazard", "A withheld hazard", tlp=withheld, analysis_id=analysis, engagement=ENGAGEMENT)
    return str(analysis)


def _published_by(served: ServedAccounts, login: str, analysis: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser.post(
        f"/api/assurance/analyses/{analysis}/gsn/publications", json={"diagram_id": "GSN@1.abcdef.case"},
        headers=served.page_headers,
    )


@pytest.mark.parametrize("withheld", [TLP_AMBER, TLP_RED])
def test_a_publisher_who_sees_only_publishable_content_is_refused_without_a_level(
    served: ServedAccounts, store: Any, withheld: str,
) -> None:
    analysis = _argument(store, withheld)
    cleared(served.identity, account(served.identity, "gil"), TLP_GREEN, writes=True)

    refused = _published_by(served, "gil", analysis)

    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["code"] == "classification_not_publishable"
    assert refused.json()["detail"]["details"]["effective_tlp"] is None
    assert withheld not in refused.text


def test_a_publisher_who_sees_the_sensitive_content_is_told_its_level(served: ServedAccounts, store: Any) -> None:
    analysis = _argument(store, TLP_AMBER)
    cleared(served.identity, account(served.identity, "ada"), TLP_RED, writes=True)

    refused = _published_by(served, "ada", analysis)

    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["details"]["effective_tlp"] == TLP_AMBER


def test_the_level_stated_is_of_what_the_publisher_sees_not_of_the_whole(
    served: ServedAccounts, store: Any,
) -> None:
    """Cleared to AMBER over an analysis holding AMBER and RED: refused at AMBER, and RED is not named."""
    analysis = _argument(store, TLP_AMBER)
    store.create_node("hazard", "A RED hazard", tlp=TLP_RED, analysis_id=analysis, engagement=ENGAGEMENT)
    cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

    refused = _published_by(served, "ada", analysis)

    assert refused.status_code == 409, refused.text
    assert refused.json()["detail"]["details"]["effective_tlp"] == TLP_AMBER
    assert TLP_RED not in refused.text
