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


# ── Over MCP, and on the finding rows (B171) ──────────────────────────────────────────────────────────────────

FINDINGS_URL = f"/api/assurance/arch-artifacts/{ANCHOR}/security-findings"


def _tool(served: ServedAccounts, holder: Any, server: Any, tool: str, arguments: dict[str, Any]) -> dict[str, Any]:
    """`tool` of `server` called as `holder`, through the access check every MCP call passes."""
    import asyncio

    from mcp.server.context import ServerRequestContext
    from mcp_types import CallToolRequestParams
    from starlette.requests import Request

    from src.domain.identity.principal import Principal, SessionCredential
    from src.infrastructure.backend.authentication import PRINCIPAL_KEY
    from src.infrastructure.mcp.operation_server import enforce_tool_access

    principal = Principal(holder.id, SessionCredential("ses_mcp"))
    request = Request({"type": "http", "app": served.app, "state": {PRINCIPAL_KEY: principal}, "headers": []})
    context = ServerRequestContext(
        session=None, lifespan_context=None, protocol_version=None,  # type: ignore[arg-type]
        method="tools/call", params={"name": tool, "arguments": arguments}, request_id=1, request=request,
    )
    entry = server._lowlevel_server.get_request_handler("tools/call")  # noqa: SLF001

    async def the_tool(ctx: Any) -> Any:
        return await entry.handler(ctx, CallToolRequestParams(name=tool, arguments=arguments))

    answer = asyncio.run(enforce_tool_access(context, the_tool))
    wire = answer.model_dump(by_alias=True, mode="json") if hasattr(answer, "model_dump") else dict(answer)
    return dict(wire.get("structuredContent") or {})


def _holder(served: ServedAccounts, login: str, level: str, *, writes: bool = False) -> Any:
    holder = account(served.identity, login, role=WRITER if writes else READER)
    return cleared(served.identity, holder, level, writes=writes)


def _listed(served: ServedAccounts, holder: Any, **arguments: Any) -> dict[str, dict[str, Any]]:
    from src.infrastructure.mcp import mcp_assurance_server

    answer = _tool(served, holder, mcp_assurance_server.mcp_assurance_read, "assurance_list_vulnerabilities", {
        "assessed_entity_id": ANCHOR, **arguments,
    })
    return {str(row["component_name"]): row for row in answer["items"]}


def test_each_listed_finding_states_its_current_assessment(served: ServedAccounts, stores: Any) -> None:
    """Over MCP and REST alike, from the one read: the engagement's highest revision the reader may see."""
    stores.vex_store.record_vex_assessment(
        anchor_entity_id=ANCHOR, canonical_component_id=_purl(SEEN), canonical_vulnerability_id=stores.vulnerability,
        vex_status="affected", justification="re-judged", author="second", engagement=ENGAGEMENT,
    )
    current = {"status": "affected", "justification": "re-judged", "author": "second", "revision": 2}

    over_mcp = _listed(served, _holder(served, "bo", TLP_AMBER))
    over_rest = {
        str(row["component_name"]): row
        for row in _browser(served, "cy", TLP_AMBER).get(FINDINGS_URL).json()["items"]
    }

    assert set(over_mcp) == set(over_rest) == {SEEN}
    assert over_mcp[SEEN]["vex_assessment"] == over_rest[SEEN]["vex_assessment"] == current
    assert over_mcp[SEEN]["assessed_component_id"] == _purl(SEEN)
    assert "vex_revisions" not in over_mcp[SEEN]


def test_the_full_listing_adds_every_revision_in_recorded_order(served: ServedAccounts, stores: Any) -> None:
    stores.vex_store.record_vex_assessment(
        anchor_entity_id=ANCHOR, canonical_component_id=_purl(SEEN), canonical_vulnerability_id=stores.vulnerability,
        vex_status="affected", justification="re-judged", author="second", engagement=ENGAGEMENT,
    )

    row = _listed(served, _holder(served, "bo", TLP_AMBER), detail="full")[SEEN]
    rest = _browser(served, "cy", TLP_AMBER).get(FINDINGS_URL, params={"detail": "full"}).json()["items"][0]

    assert [(r["revision"], r["status"], r["justification"]) for r in row["vex_revisions"]] == [
        (1, "not_affected", f"judged about {SEEN}"), (2, "affected", "re-judged"),
    ]
    assert rest["vex_revisions"] == row["vex_revisions"]


def test_a_finding_nobody_has_judged_states_no_assessment(served: ServedAccounts, stores: Any) -> None:
    """Another engagement's judgement of the same pair says nothing about this engagement's finding."""
    olga = _holder(served, "olga", TLP_RED)
    connection = stores.store._thread_conn_or_none()  # noqa: SLF001
    connection.execute("DELETE FROM vex_assessments WHERE engagement = ?", (ENGAGEMENT,))
    connection.commit()

    rows = _listed(served, olga)

    assert set(rows) == {SEEN, ABOVE}
    assert all("vex_assessment" not in row for row in rows.values()), rows


def test_a_writer_records_an_assessment_over_mcp(served: ServedAccounts, stores: Any) -> None:
    from src.infrastructure.mcp import mcp_assurance_server

    ada = _holder(served, "ada", TLP_AMBER, writes=True)
    made = _tool(served, ada, mcp_assurance_server.mcp_assurance_write, "assurance_record_vex_assessment", {
        "anchor_entity_id": ANCHOR, "canonical_component_id": _purl(SEEN),
        "canonical_vulnerability_id": stores.vulnerability, "vex_status": "fixed", "justification": "upgraded",
    })

    assert made["revision"] == 2, made
    assert _listed(served, ada)[SEEN]["vex_assessment"]["status"] == "fixed"


def test_an_mcp_write_about_a_finding_they_do_not_see_is_not_found_and_records_nothing(
    served: ServedAccounts, stores: Any,
) -> None:
    from src.infrastructure.mcp import mcp_assurance_server

    ada = _holder(served, "ada", TLP_AMBER, writes=True)
    before = _recorded(stores)

    answers = [
        _tool(served, ada, mcp_assurance_server.mcp_assurance_write, "assurance_record_vex_assessment", {
            "anchor_entity_id": ANCHOR, "canonical_component_id": _purl(component),
            "canonical_vulnerability_id": stores.vulnerability, "vex_status": "affected",
        })
        for component in HIDDEN
    ]

    assert {answer["error"]["code"] for answer in answers} == {"not_found"}, answers
    assert len({answer["error"]["message"] for answer in answers}) == 1
    assert _recorded(stores) == before


def test_a_suppressing_status_without_a_justification_is_refused_over_mcp(served: ServedAccounts, stores: Any) -> None:
    from src.infrastructure.mcp import mcp_assurance_server

    ada = _holder(served, "ada", TLP_AMBER, writes=True)
    answer = _tool(served, ada, mcp_assurance_server.mcp_assurance_write, "assurance_record_vex_assessment", {
        "anchor_entity_id": ANCHOR, "canonical_component_id": _purl(SEEN),
        "canonical_vulnerability_id": stores.vulnerability, "vex_status": "not_affected",
    })

    assert "error" in answer, answer
    assert "justification" in str(answer["error"]), answer
