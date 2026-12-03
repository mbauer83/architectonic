"""A VEX assessment is read and recorded only where the caller sees the finding it assesses.

Old behaviour: the revisions of a (component, vulnerability) pair were filtered by the assessments' own level
and engagement, and a write was checked against nothing. A reader cleared to TLP:AMBER read the status and the
justification recorded about a TLP:RED component's finding, whose impact answered them 404; an AMBER writer
recorded a new revision for it, and the revision number told that somebody had assessed it. The canonical
vulnerability id is derived from the public identifier, so knowing it is no clearance.

Now both answer not found unless the caller sees a finding of that vulnerability in that component at that
element: of their engagement, the finding and its component within their clearance. A pair nothing reports,
one only another engagement reports and one above the clearance are answered alike.

No write path sets a security record's level after ingest, so the levels are written into the test's own
scratch store directly.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from src.application.access.default_policies import READER, WRITER
from src.domain.assurance.classification import TLP_AMBER, TLP_RED
from src.infrastructure.assurance import served_engagement_upgrade
from src.infrastructure.assurance._snapshot_store import SQLCipherSnapshotStore
from src.infrastructure.assurance._vex_assessment_store import SQLCipherVexAssessmentStore
from src.infrastructure.mcp.assurance_mcp.context import AssuranceContext
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.assurance_store_template import provision_store
from tests.support.identity_fixtures import account, cleared

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

HTTPS = "https://localhost:8000"
OTHER = "ENG-B"
ANCHOR = "APP@1.aaaaaa"
VULNERABILITY = "CVE-2026-4242"
URL = f"/api/assurance/arch-artifacts/{ANCHOR}/vex-assessments"

#: The components of the fixture: seen by an AMBER analyst of the engagement, above their clearance, and
#: another engagement's on the same element. `UNREPORTED` is in no snapshot.
SEEN, ABOVE, ELSEWHERE, UNREPORTED = "seen", "above", "elsewhere", "unreported"
HIDDEN = (ABOVE, ELSEWHERE, UNREPORTED)


def _purl(component: str) -> str:
    return f"pkg:pypi/lib-{component}@1"


@pytest.fixture()
def serving(tmp_path: Path) -> Iterator[list[str]]:
    names = [ENGAGEMENT, OTHER]
    for name in names:
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    yield names
    _served.serve_none()


@pytest.fixture()
def served(tmp_path: Path, serving: list[str]) -> ServedAccounts:
    return serving_accounts(
        tmp_path, transport="https", public_origin=HTTPS, served=lambda: [(name, None) for name in serving],
    )


def _ingested(stores: SimpleNamespace, engagement: str, components: dict[str, str]) -> None:
    """An active snapshot of `engagement` for the element: each component at its level, with a finding of the
    vulnerability at the same level."""
    snapshots, snapshot_id = stores.snapshot_store, f"SNAP@{engagement}"
    snapshots.create_staging_snapshot(
        snapshot_id=snapshot_id, anchor_entity_id=ANCHOR, request_id=f"r-{snapshot_id}",
        request_payload_digest=f"d-{snapshot_id}", engagement=engagement,
    )
    snapshots.populate_snapshot(
        snapshot_id,
        components=[{"component_id": name, "name": name, "purl": _purl(name), "tlp": tlp}
                    for name, tlp in components.items()],
        findings=[{"component_id": name, "external_ids": [VULNERABILITY]} for name in components],
    )
    connection = stores.store._thread_conn_or_none()  # noqa: SLF001
    for name, tlp in components.items():
        connection.execute(
            "UPDATE snapshot_components SET tlp = ? WHERE snapshot_id = ? AND source_component_id = ?",
            (tlp, snapshot_id, name),
        )
        connection.execute(
            "UPDATE snapshot_vulnerability_findings SET tlp = ? WHERE component_id IN "
            "(SELECT component_id FROM snapshot_components WHERE snapshot_id = ? AND source_component_id = ?)",
            (tlp, snapshot_id, name),
        )
    connection.commit()
    snapshots.complete_snapshot(snapshot_id)
    snapshots.activate_snapshot(snapshot_id)


@pytest.fixture()
def stores(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, serving: list[str]) -> Iterator[SimpleNamespace]:
    """A store where each reported component's finding already carries one assessment, recorded under its own
    engagement by someone who saw it."""
    from src.infrastructure.assurance._sqlcipher_store import SQLCipherAssuranceStore

    store = SQLCipherAssuranceStore(
        provision_store(tmp_path / "assurance" / "store.db"),
        sole_engagement=served_engagement_upgrade.sole_served_engagement,
    )
    store.unlock()
    opened = SimpleNamespace(
        store=store, archive=SimpleNamespace(append=lambda *_a, **_k: None),
        snapshot_store=SQLCipherSnapshotStore(store._thread_conn_or_none),  # noqa: SLF001
        vex_store=SQLCipherVexAssessmentStore(store._thread_conn_or_none),  # noqa: SLF001
        store_backend="sqlcipher", signals_backend="sqlcipher-colocated", archive_backend="standard",
    )
    monkeypatch.setattr(AssuranceContext, "_bundle", lambda _self: opened)
    monkeypatch.setattr(AssuranceContext, "max_classification", property(lambda _self: TLP_RED))
    _ingested(opened, ENGAGEMENT, {SEEN: TLP_AMBER, ABOVE: TLP_RED})
    _ingested(opened, OTHER, {ELSEWHERE: TLP_AMBER})
    opened.vulnerability = str(opened.snapshot_store.resolve_canonical_id(VULNERABILITY))
    for component, engagement in ((SEEN, ENGAGEMENT), (ABOVE, ENGAGEMENT), (ELSEWHERE, OTHER)):
        opened.vex_store.record_vex_assessment(
            anchor_entity_id=ANCHOR, canonical_component_id=_purl(component),
            canonical_vulnerability_id=opened.vulnerability, vex_status="not_affected",
            justification=f"judged about {component}", author="seeder", engagement=engagement,
        )
    yield opened
    store.lock()


def _browser(served: ServedAccounts, login: str, level: str, *, writes: bool = False) -> Any:
    cleared(served.identity, account(served.identity, login, role=WRITER if writes else READER), level, writes=writes)
    browser = served.client(origin=HTTPS)
    assert served.log_in(browser, login).status_code == 200
    return browser


def _read(browser: Any, stores: SimpleNamespace, component: str) -> Any:
    return browser.get(URL, params={
        "canonical_component_id": _purl(component), "canonical_vulnerability_id": stores.vulnerability,
    })


def _record(browser: Any, served: ServedAccounts, stores: SimpleNamespace, component: str) -> Any:
    return browser.post(URL, headers=served.page_headers, json={
        "canonical_component_id": _purl(component), "canonical_vulnerability_id": stores.vulnerability,
        "vex_status": "affected",
    })


def _refusal(answer: Any) -> tuple[int, str, str]:
    detail = answer.json()["detail"]
    return answer.status_code, detail["code"], detail["message"]


def _recorded(stores: SimpleNamespace) -> list[tuple[str, int, str]]:
    return sorted(
        (str(row["canonical_component_id"]), int(row["revision"]), str(row["vex_status"]))
        for row in stores.vex_store.list_anchor_assessments(ANCHOR)
    )


def test_an_analyst_reads_the_assessments_of_a_finding_they_see(served: ServedAccounts, stores: Any) -> None:
    bo = _browser(served, "bo", TLP_AMBER)

    answer = _read(bo, stores, SEEN)

    assert answer.status_code == 200, answer.text
    assert [item["justification"] for item in answer.json()["items"]] == [f"judged about {SEEN}"]


def test_the_assessments_of_a_finding_they_do_not_see_are_not_found(served: ServedAccounts, stores: Any) -> None:
    """Above the clearance, another engagement's, and reported by nothing: one answer for all three."""
    bo = _browser(served, "bo", TLP_AMBER)

    refusals = {component: _refusal(_read(bo, stores, component)) for component in HIDDEN}

    assert {status for status, _code, _message in refusals.values()} == {404}, refusals
    assert len(set(refusals.values())) == 1, refusals
    assert all("judged about" not in _read(bo, stores, component).text for component in HIDDEN)


def test_whoever_sees_the_finding_reads_its_assessments(served: ServedAccounts, stores: Any) -> None:
    olga = _browser(served, "olga", TLP_RED)

    answer = _read(olga, stores, ABOVE)

    assert answer.status_code == 200, answer.text
    assert [item["justification"] for item in answer.json()["items"]] == [f"judged about {ABOVE}"]


def test_a_writer_assesses_a_finding_they_see(served: ServedAccounts, stores: Any) -> None:
    ada = _browser(served, "ada", TLP_AMBER, writes=True)

    made = _record(ada, served, stores, SEEN)

    assert made.status_code == 200, made.text
    assert made.json()["revision"] == 2


def test_a_write_about_a_finding_they_do_not_see_is_not_found_and_records_nothing(
    served: ServedAccounts, stores: Any,
) -> None:
    ada = _browser(served, "ada", TLP_AMBER, writes=True)
    before = _recorded(stores)

    refusals = {component: _refusal(_record(ada, served, stores, component)) for component in HIDDEN}

    assert {status for status, _code, _message in refusals.values()} == {404}, refusals
    assert len(set(refusals.values())) == 1, refusals
    assert _recorded(stores) == before


def test_whoever_sees_the_finding_assesses_it(served: ServedAccounts, stores: Any) -> None:
    olga = _browser(served, "olga", TLP_RED, writes=True)

    made = _record(olga, served, stores, ABOVE)

    assert made.status_code == 200, made.text
    assert made.json()["revision"] == 2
