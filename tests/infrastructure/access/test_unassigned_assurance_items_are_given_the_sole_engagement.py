"""While one engagement is served, the store gives it the assurance items that record none, once and for good.

Old behaviour: an item made before 0.13.0 has no engagement, and on every read counted as the served
engagement's where exactly one was served. Attaching a second engagement later therefore hid it from that
engagement's readers. Now each store's upgrade on open writes the one served engagement into every item that
records none — and so does attaching a second engagement, for what was made with none since the open. Where
several engagements are served, nothing is written.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.access.default_policies import READER
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.infrastructure.assurance import served_engagement_upgrade, store_factory
from src.infrastructure.assurance._private_git_store import PrivateGitAssuranceStore
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts
from tests.support.assurance_store_template import provision_store
from tests.support.identity_fixtures import account, cleared

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"


def _serve(*names: str) -> None:
    _served.serve_none()
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, Path(name)), beside_the_others=True)  # type: ignore[arg-type]


@pytest.fixture(autouse=True)
def _nothing_served_after() -> Iterator[None]:
    yield
    _served.serve_none()


@pytest.fixture()
def db(tmp_path: Path) -> Path:
    pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")
    return provision_store(tmp_path / "assurance" / "store.db")


def _opened(db: Path) -> Any:
    """The store as the backend's factory builds it: told the sole served engagement when it opens."""
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore

    store = SQLCipherAssuranceStore(db, sole_engagement=served_engagement_upgrade.sole_served_engagement)
    store.unlock()
    return store


def _made_before_engagements_were_recorded(db: Path) -> tuple[str, str, str]:
    """An analysis, a node and an edge that record no engagement, as a store written before 0.13.0 holds."""
    store = _opened(db)
    analysis = store.create_analysis("Pump", "STPA", tlp=TLP_AMBER)
    hazard = store.create_node("hazard", "Old hazard", tlp=TLP_AMBER, analysis_id=analysis)
    loss = store.create_node("loss", "Old loss", tlp=TLP_AMBER, analysis_id=analysis)
    edge = store.add_edge(hazard, loss, "leads-to")
    store.lock()
    return analysis, hazard, edge


def _engagements(store: Any, analysis: str, node: str) -> set[object]:
    return {
        store.get_analysis(analysis)["engagement"],
        store.get_node(node)["engagement"],
        *(edge["engagement"] for edge in store.list_edges()),
    }


class TestOnOpen:
    def test_one_engagement_served_gives_it_every_item_that_records_none(self, db: Path) -> None:
        _serve()
        analysis, node, _edge = _made_before_engagements_were_recorded(db)
        _serve(ENGAGEMENT)

        store = _opened(db)

        assert _engagements(store, analysis, node) == {ENGAGEMENT}
        store.lock()

    def test_several_engagements_served_write_nothing(self, db: Path) -> None:
        _serve()
        analysis, node, _edge = _made_before_engagements_were_recorded(db)
        _serve(ENGAGEMENT, OTHER)

        store = _opened(db)

        assert _engagements(store, analysis, node) == {None}
        store.lock()

    def test_a_recorded_engagement_is_never_moved(self, db: Path) -> None:
        _serve()
        store = _opened(db)
        kept = store.create_node("hazard", "Of the other engagement", tlp=TLP_AMBER, engagement=OTHER)
        store.lock()
        _serve(ENGAGEMENT)

        store = _opened(db)

        assert store.get_node(kept)["engagement"] == OTHER
        store.lock()

    def test_a_file_store_is_upgraded_on_open_too(self, tmp_path: Path) -> None:
        unassigned = PrivateGitAssuranceStore(tmp_path / "git")
        unassigned.unlock()
        node = unassigned.create_node("hazard", "Old hazard", tlp=TLP_AMBER)
        unassigned.lock()

        upgraded = PrivateGitAssuranceStore(tmp_path / "git", sole_engagement=lambda: ENGAGEMENT)
        upgraded.unlock()

        assert upgraded.get_node(node)["engagement"] == ENGAGEMENT  # type: ignore[index]


def test_a_file_store_assigns_only_the_items_it_is_given() -> None:
    from tempfile import TemporaryDirectory

    with TemporaryDirectory() as directory:
        store = PrivateGitAssuranceStore(Path(directory))
        store.unlock()
        chosen = store.create_node("hazard", "Chosen", tlp=TLP_AMBER)
        passed_over = store.create_node("hazard", "Passed over", tlp=TLP_AMBER)

        assert store.assign_unassigned(ENGAGEMENT, only={chosen}) == 1
        assert store.get_node(chosen)["engagement"] == ENGAGEMENT  # type: ignore[index]
        assert store.get_node(passed_over)["engagement"] is None  # type: ignore[index]


class TestASecondEngagement:
    def test_items_assigned_while_one_was_served_stay_visible_once_another_is_attached(
        self, db: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _serve()
        _analysis, node, _edge = _made_before_engagements_were_recorded(db)
        _serve(ENGAGEMENT)
        store = _opened(db)
        _serve(ENGAGEMENT, OTHER)
        bundle = SimpleNamespace(
            store=store, archive=SimpleNamespace(append=lambda *_a, **_k: None), snapshot_store=None,
            vex_store=None, store_backend="sqlcipher", signals_backend="sqlcipher", archive_backend="standard",
        )
        monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: bundle)
        monkeypatch.setattr(AssuranceContext, "max_classification", property(lambda _self: TLP_RED))
        served = serving_accounts(
            tmp_path, transport="https", public_origin=HTTPS,
            served=lambda: [(ENGAGEMENT, None), (OTHER, None)],
        )
        cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
        browser = served.client(origin=HTTPS)
        assert served.log_in(browser, "bo").status_code == 200

        listed = browser.get("/api/assurance/nodes")

        assert listed.status_code == 200, listed.text
        assert node in {item["node_id"] for item in listed.json()["items"]}
        store.lock()

    def test_attaching_one_gives_the_engagement_served_what_was_made_with_none_since_the_open(
        self, db: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _serve(ENGAGEMENT)
        store = _opened(db)
        made_since = store.create_node("hazard", "Made by a command-line tool", tlp=TLP_AMBER)
        monkeypatch.setattr(store_factory, "_instances", {"workspace": SimpleNamespace(store=store)})

        assert served_engagement_upgrade.assign_before_another_engagement_is_served() == 1

        assert store.get_node(made_since)["engagement"] == ENGAGEMENT
        _serve(ENGAGEMENT, OTHER)
        later = store.create_node("hazard", "Made with none while two are served", tlp=TLP_AMBER)
        assert served_engagement_upgrade.assign_before_another_engagement_is_served() == 0
        assert store.get_node(later)["engagement"] is None
        store.lock()
