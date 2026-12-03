"""Each engagement holds its own active security-signal snapshot of an element.

Old behaviour: the store held one active snapshot per element whatever the engagement, so once an element was
promoted to the enterprise and referenced by other engagements, a second engagement's ingest for it was refused
422 — which locked the owning team out of signals for its own service once another engagement had ingested,
and told the refused caller that another engagement had assessed it. Assessing it (VEX) was refused the same way.

Now the active snapshot is keyed by (element, engagement): an ingest supersedes only its own engagement's active
snapshot; VEX revisions are numbered per engagement. Another engagement's snapshot stays invisible and cannot be
deleted. Every per-element read resolves within the reader's engagements: a list read answers the active snapshots
of every engagement the reader reads, each row labelled with its engagement; the metrics, one posture, are of the
snapshot of the engagement the request addressed.

Every store here is a scratch store under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.access.clearance import EngagementReach, reach
from src.application.access.default_policies import READER
from src.application.access.grants import Grant
from src.application.assurance.reader_reach import reaching_with
from src.application.identity.roles import assign_role
from src.application.security_signals.command import (
    IngestActivated,
    IngestBundle,
    IngestInvalid,
    ingest_security_signals,
)
from src.application.security_signals.vex import RecordVexRequest, VexRecorded, record_vex_assessment
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.domain.assurance.security_signal_snapshot import AnchorDescriptor
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.assurance import served_engagement_upgrade
from src.infrastructure.assurance._snapshot_store import SQLCipherSnapshotStore
from src.infrastructure.assurance._vex_assessment_store import SQLCipherVexAssessmentStore
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import provision_store
from tests.support.identity_fixtures import NOW, account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"
ELEMENT = "APP@1.aaaaaa"
VULNERABILITY = "CVE-2026-4343"


@pytest.fixture()
def serving(tmp_path: Path) -> Iterator[list[str]]:
    names = [ENGAGEMENT, OTHER]
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield names
    _served.serve_none()


@pytest.fixture()
def stores(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, serving: list[str]) -> Iterator[SimpleNamespace]:
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore

    store = SQLCipherAssuranceStore(
        provision_store(tmp_path / "assurance" / "store.db"),
        sole_engagement=served_engagement_upgrade.sole_served_engagement,
    )
    store.unlock()
    signals = SimpleNamespace(
        store=store, archive=SimpleNamespace(append=lambda *_a, **_k: None),
        snapshot_store=SQLCipherSnapshotStore(store._thread_conn_or_none),  # noqa: SLF001
        vex_store=SQLCipherVexAssessmentStore(store._thread_conn_or_none),  # noqa: SLF001
        store_backend="sqlcipher", signals_backend="sqlcipher-colocated", archive_backend="standard",
    )
    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: signals)
    monkeypatch.setattr(AssuranceContext, "max_classification", property(lambda _self: TLP_RED))
    yield signals
    store.lock()


@pytest.fixture()
def served(tmp_path: Path, serving: list[str]) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(name, None) for name in serving],
    )


def _in(engagement: str, act: Callable[[], Any]) -> Any:
    """`act` as the work of a writer cleared to TLP:RED who reads only `engagement` and addresses it."""
    writer = reach(
        deployment_ceiling=TLP_RED, clearance=TLP_RED, transport_cap=None,
        engagements=EngagementReach(engagement, frozenset({engagement}), (ENGAGEMENT, OTHER)),
    )
    with reaching_with(lambda: writer):
        return act()


def _ingest(stores: SimpleNamespace, engagement: str, request_id: str, library: str) -> Any:
    bundle = IngestBundle(
        anchor_entity_id=ELEMENT, request_id=request_id,
        components=({"component_id": "C1", "name": library, "purl": f"pkg:pypi/{library}@1", "tlp": TLP_AMBER},),
        findings=({"component_id": "C1", "external_ids": [VULNERABILITY], "tlp": TLP_AMBER},),
    )
    known = SimpleNamespace(describe_anchor=lambda entity_id: AnchorDescriptor(entity_id, "application-component"))
    return _in(engagement, lambda: ingest_security_signals(
        bundle, store=stores.snapshot_store, new_snapshot_id=lambda: f"SNAP@{request_id}", anchor_reader=known,
    ))


def _both_ingested(stores: SimpleNamespace) -> dict[str, str]:
    made = {name: _ingest(stores, name, f"scan-{name}", f"lib-of-{name}") for name in (ENGAGEMENT, OTHER)}
    assert all(isinstance(result, IngestActivated) for result in made.values()), made
    return {name: result.snapshot_id for name, result in made.items()}


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _reader(served: ServedAccounts, *also: str) -> Any:
    bo = cleared(served.identity, account(served.identity, "bo", role=READER), TLP_AMBER)
    for engagement in also:
        assign_role(served.identity, Grant("account", bo.id, READER, GrantScope(engagement)), actor="test", now=NOW)
    return _browser(served, "bo")


def _components(browser: Any, prefix: str = "") -> list[tuple[str, str]]:
    answer = browser.get(f"{prefix}/api/assurance/arch-artifacts/{ELEMENT}/security-components")
    assert answer.status_code == 200, answer.text
    return sorted((item["name"], item["engagement"]) for item in answer.json()["items"])


class TestTwoEngagementsIngestForOneElement:
    def test_each_ingest_is_activated_and_neither_supersedes_the_other(self, stores: SimpleNamespace) -> None:
        snapshots = _both_ingested(stores)

        for engagement, snapshot_id in snapshots.items():
            assert stores.snapshot_store.get_snapshot(snapshot_id)["status"] == "active", engagement
            assert stores.snapshot_store.get_active_snapshot(ELEMENT, engagement=engagement)["snapshot_id"] == (
                snapshot_id)

    def test_superseding_stays_within_the_engagement(self, stores: SimpleNamespace) -> None:
        first = _both_ingested(stores)

        again = _ingest(stores, ENGAGEMENT, "rescan", f"lib-of-{ENGAGEMENT}-2")

        assert isinstance(again, IngestActivated), again
        assert again.superseded_snapshot_id == first[ENGAGEMENT]
        assert stores.snapshot_store.get_snapshot(first[ENGAGEMENT])["status"] == "superseded"
        assert stores.snapshot_store.get_snapshot(first[OTHER])["status"] == "active"

    def test_a_request_key_another_engagement_used_is_refused_without_naming_its_snapshot(
        self, stores: SimpleNamespace,
    ) -> None:
        theirs = _ingest(stores, OTHER, "shared-key", "lib-of-them")

        refused = _ingest(stores, ENGAGEMENT, "shared-key", "lib-of-us")

        assert isinstance(refused, IngestInvalid), refused
        assert [error.field for error in refused.errors] == ["request_id"]
        assert theirs.snapshot_id not in str(refused) and OTHER not in str(refused)


class TestEachReaderSeesTheirEngagementsSnapshots:
    def test_a_reader_of_one_engagement_sees_only_its_own(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        _both_ingested(stores)
        bo = _reader(served)

        assert _components(bo) == [(f"lib-of-{ENGAGEMENT}", ENGAGEMENT)]
        findings = bo.get(f"/api/assurance/arch-artifacts/{ELEMENT}/security-findings").json()["items"]
        assert [finding["engagement"] for finding in findings] == [ENGAGEMENT]
        stats = bo.get("/api/assurance/security-stats").json()
        assert [(e["entity_id"], e["engagement"]) for e in stats["assessed_entities"]] == [(ELEMENT, ENGAGEMENT)]
        impact = bo.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        assert [entity["engagement"] for entity in impact["affected"]] == [ENGAGEMENT]

    def test_a_reader_of_both_sees_both_each_labelled_with_its_engagement(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        _both_ingested(stores)
        bo = _reader(served, OTHER)

        assert _components(bo) == [(f"lib-of-{ENGAGEMENT}", ENGAGEMENT), (f"lib-of-{OTHER}", OTHER)]
        stats = bo.get("/api/assurance/security-stats").json()
        assert {(e["entity_id"], e["engagement"]) for e in stats["assessed_entities"]} == {
            (ELEMENT, ENGAGEMENT), (ELEMENT, OTHER)}
        impact = bo.get(f"/api/assurance/vulnerabilities/{VULNERABILITY}/impact").json()
        assert sorted(entity["engagement"] for entity in impact["affected"]) == [ENGAGEMENT, OTHER]

    def test_the_posture_is_the_addressed_engagements(self, served: ServedAccounts, stores: SimpleNamespace) -> None:
        snapshots = _both_ingested(stores)
        bo = _reader(served, OTHER)

        here = bo.get(f"/api/assurance/arch-artifacts/{ELEMENT}/security-metrics").json()
        there = bo.get(f"/e/{OTHER}/api/assurance/arch-artifacts/{ELEMENT}/security-metrics").json()

        assert (here["basis_snapshot_id"], here["basis_engagement"]) == (snapshots[ENGAGEMENT], ENGAGEMENT)
        assert (there["basis_snapshot_id"], there["basis_engagement"]) == (snapshots[OTHER], OTHER)

    def test_a_reader_of_one_engagement_is_shown_no_posture_at_anothers_address(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        """Only its own engagement's snapshot of the element exists for it; another's is not there."""
        _ingest(stores, OTHER, "scan-them", "lib-of-them")
        bo = _reader(served)

        answer = bo.get(f"/api/assurance/arch-artifacts/{ELEMENT}/security-metrics").json()

        assert answer["content_state"] == "no_active_snapshot"
        assert _components(bo) == []


class TestVexIsAssessedPerEngagement:
    def test_each_engagement_numbers_its_own_revisions_and_reads_only_its_own(self, stores: SimpleNamespace) -> None:
        for name in (ENGAGEMENT, OTHER):
            assert isinstance(_ingest(stores, name, f"scan-{name}", "shared"), IngestActivated)
        vulnerability = stores.snapshot_store.resolve_canonical_id(VULNERABILITY)

        def assessed(engagement: str) -> Any:
            return _in(engagement, lambda: record_vex_assessment(RecordVexRequest(
                anchor_entity_id=ELEMENT, canonical_component_id="pkg:pypi/shared@1",
                canonical_vulnerability_id=vulnerability, vex_status="under_investigation", justification="",
                author="analyst",
            ), store=stores.vex_store, findings=stores.snapshot_store))

        mine, theirs, mine_again = assessed(ENGAGEMENT), assessed(OTHER), assessed(ENGAGEMENT)

        assert all(isinstance(result, VexRecorded) for result in (mine, theirs, mine_again))
        assert (mine.revision, theirs.revision, mine_again.revision) == (1, 1, 2)
        assert len({mine.assessment_id, theirs.assessment_id, mine_again.assessment_id}) == 3


class TestAnotherEngagementsSnapshotCannotBeDeleted:
    def test_deleting_by_element_deletes_only_the_callers_engagements(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        snapshots = _both_ingested(stores)
        cleared(served.identity, account(served.identity, "ada"), TLP_AMBER, writes=True)

        answer = _browser(served, "ada").delete(
            f"/api/assurance/arch-artifacts/{ELEMENT}/security-snapshots", headers=served.page_headers,
        )

        assert answer.status_code == 200, answer.text
        assert stores.snapshot_store.get_snapshot(snapshots[ENGAGEMENT]) is None
        assert stores.snapshot_store.get_snapshot(snapshots[OTHER]) is not None
        assert OTHER not in answer.text and snapshots[OTHER] not in answer.text


class TestAnUnassignedActiveSnapshotIsGivenAnEngagement:
    def test_superseded_where_that_engagement_already_holds_one(
        self, served: ServedAccounts, stores: SimpleNamespace,
    ) -> None:
        old = "SNAP@old"
        snapshots = stores.snapshot_store
        snapshots.create_staging_snapshot(
            snapshot_id=old, anchor_entity_id=ELEMENT, request_id="r-old", request_payload_digest="d-old",
        )
        snapshots.populate_snapshot(old, components=[], findings=[])
        snapshots.complete_snapshot(old)
        snapshots.activate_snapshot(old)
        ours = _ingest(stores, ENGAGEMENT, "scan-ours", "lib-of-us")
        cleared(served.identity, account(served.identity, "olga", administrator=True, role=None), TLP_AMBER)

        answer = _browser(served, "olga").post(
            "/api/assurance/assign-engagement", json={"engagement": ENGAGEMENT, "dry_run": False},
            headers=served.page_headers,
        )

        assert answer.status_code == 200, answer.text
        assert (snapshots.get_snapshot(old)["engagement"], snapshots.get_snapshot(old)["status"]) == (
            ENGAGEMENT, "superseded")
        assert snapshots.get_active_snapshot(ELEMENT, engagement=ENGAGEMENT)["snapshot_id"] == ours.snapshot_id


#: The signals schema the last release (0.12.2) wrote, frozen.
PREVIOUS_RELEASE_SIGNALS = Path(__file__).parents[2] / "fixtures" / "previous_release" / "signals_v0_12_2.sql"


def _shape(conn: Any) -> dict[str, Any]:
    """Every table's columns and every index's definition: what a store is, without its rows."""
    tables = [row[0] for row in conn.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
    return {
        "columns": {
            table: sorted(tuple(column)[1:] for column in conn.execute(f"PRAGMA table_info({table})"))
            for table in tables
        },
        "indexes": sorted(
            " ".join(str(row[1]).split())
            for row in conn.execute("SELECT name, sql FROM sqlite_master WHERE type = 'index' AND sql IS NOT NULL")
        ),
    }


def test_a_signals_store_the_last_release_wrote_opens_in_the_current_shape_with_its_rows(tmp_path: Path) -> None:
    """A store 0.12.2 wrote (signals schema 3) upgrades in one step to exactly the shape a new store is created
    with. It held at most one active snapshot per element: its rows are kept, the active one stays active, its VEX
    revisions keep their ids, and its findings read as reporting no identifiers of their own."""
    import sqlite3

    from src.domain.assurance.signals_schema import SIGNALS_SCHEMA_VERSION
    from src.infrastructure.assurance._signals_migrations import apply_signals_migrations, signals_schema_version

    conn = sqlite3.connect(tmp_path / "signals.db")
    conn.executescript(PREVIOUS_RELEASE_SIGNALS.read_text())
    conn.execute(
        "INSERT INTO security_signal_snapshots (snapshot_id, anchor_entity_id, request_id, request_payload_digest, "
        "status, started_at) VALUES ('SNAP@1', ?, 'r', 'd', 'active', '2026-01-01')",
        (ELEMENT,),
    )
    conn.execute("INSERT INTO snapshot_components (component_id, snapshot_id, name) VALUES ('C@1', 'SNAP@1', 'x')")
    conn.execute(
        "INSERT INTO snapshot_vulnerability_findings (finding_id, snapshot_id, component_id, "
        "canonical_vulnerability_id) VALUES ('F@1', 'SNAP@1', 'C@1', ?)",
        (VULNERABILITY,),
    )
    conn.execute(
        "INSERT INTO vex_assessments (assessment_id, anchor_entity_id, canonical_component_id, "
        "canonical_vulnerability_id, revision, vex_status, author, created_at) "
        "VALUES ('VEX@kept', ?, 'pkg:pypi/x@1', ?, 1, 'affected', 'a', '2026-01-01')",
        (ELEMENT, VULNERABILITY),
    )
    conn.commit()
    assert signals_schema_version(conn) == 3

    assert apply_signals_migrations(conn) == SIGNALS_SCHEMA_VERSION == 4
    assert signals_schema_version(conn) == SIGNALS_SCHEMA_VERSION
    fresh = sqlite3.connect(tmp_path / "fresh.db")
    apply_signals_migrations(fresh)
    assert _shape(conn) == _shape(fresh)
    assert [tuple(row) for row in conn.execute(
        "SELECT snapshot_id, status, engagement FROM security_signal_snapshots")] == [("SNAP@1", "active", None)]
    findings = conn.execute("SELECT finding_id, external_ids FROM snapshot_vulnerability_findings")
    assert [tuple(row) for row in findings] == [("F@1", "[]")]
    assert [tuple(row) for row in conn.execute("SELECT assessment_id, engagement FROM vex_assessments")] == [
        ("VEX@kept", None)]
    fresh.close()
    conn.close()
