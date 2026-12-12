"""A promoted element has one identity in the assurance store: its original (enterprise) id.

Old behaviour: promotion leaves the engagement a `global-artifact-reference` proxy with an id of its own, and
moves the engagement's relations to it. Binding stored whatever id it was given, so a reference made by the proxy
id and one made by the original id read as two elements in every per-element read (the FMEA rows, the coverage
check), the dangling check accepted a proxy id as resolved, and the MCP architecture reads listed the proxy and
gave relation ends at it, so an agent was handed the proxy id to bind with. REST showed a relation's target as
the enterprise element but its source as the proxy.

Now binding stores the original id; a proxy-id reference stored before reads as the original; MCP lists no proxy
and shows relation ends as REST does, both ends resolved; and `assurance_verify` reports proxy-id references with
the enterprise id each stands for, within the caller's view.

Every store and repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest

from src.application.assurance import mutations
from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.fmea_architecture import ArchitectureBasis, read_architecture_basis
from src.application.assurance.fmea_matrix import AnalysisMatrix, matrix_of_analysis
from src.application.verification.assurance_verifier import verify_store
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.assurance.arch_ref_resolver import dangling_arch_refs
from src.infrastructure.mcp import mcp_artifact_server
from tests.support.assurance_store_template import unlocked_store_at

pytest.importorskip("sqlcipher3", reason="sqlcipher3 not installed")

LOCAL = "REQ@1000000401.GarSrc.local-requirement"
ORIGINAL = "REQ@1000000402.GarTgt.global-requirement"
PROXY = "GAR@1000000403.GarPrx.global-requirement"
ORIGINAL_KEY = "REQ@1000000402.GarTgt"
PROXY_KEY = "GAR@1000000403.GarPrx"


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _entity_md(artifact_id: str, artifact_type: str, name: str) -> str:
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: {artifact_type}\nname: \"{name}\"\nversion: 0.1.0\n"
        f"status: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n## {name}\n"
    )


def _proxy_md() -> str:
    return (
        f"---\nartifact-id: {PROXY}\nartifact-type: global-artifact-reference\nname: Global Requirement\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\nglobal-artifact-id: {ORIGINAL}\n"
        "global-artifact-type: entity\nglobal-artifact-entity-type: requirement\n---\n\n<!-- §content -->\n\n"
        f"## Global Requirement\n\nEngagement-repo proxy for promoted entity `{ORIGINAL}`.\n"
    )


def _outgoing_md(source_id: str, conn_type: str, target_id: str) -> str:
    return (
        f"---\nsource-entity: {source_id}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n"
        f"<!-- §connections -->\n\n### {conn_type} → {target_id}\n"
    )


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """An engagement holding a local requirement, the proxy of a promoted one, a relation from the local one to
    the proxy and one from the proxy (as promotion leaves the promoted element's own relations)."""
    root = tmp_path / "engagements" / "ENG-GAR" / "architecture-repository"
    _write(root / "model/motivation/requirement" / f"{LOCAL}.md", _entity_md(LOCAL, "requirement", "Local"))
    _write(root / "model/common/global-artifact-reference" / f"{PROXY}.md", _proxy_md())
    _write(
        root / "model/motivation/requirement" / f"{LOCAL}.outgoing.md",
        _outgoing_md(LOCAL, "archimate-composition", PROXY),
    )
    _write(
        root / "model/common/global-artifact-reference" / f"{PROXY}.outgoing.md",
        _outgoing_md(PROXY, "archimate-association", LOCAL),
    )
    return root


@pytest.fixture()
def index(repo: Path) -> Any:
    built = shared_artifact_index(repo)
    built.refresh()
    return built


@pytest.fixture()
def store(tmp_path: Path) -> Iterator[Any]:
    with unlocked_store_at(tmp_path / "assurance" / "store.db") as opened:
        yield opened


def _basis(index: Any) -> ArchitectureBasis:
    return read_architecture_basis(index, connection_types=process_runtime_catalogs().ontology)


class _NoArchive:
    def append(self, *_args: object, **_kwargs: object) -> None:
        return None


class TestBinding:
    def test_a_proxy_id_is_stored_as_the_element_it_stands_for(self, store: Any, index: Any) -> None:
        node = store.create_node("control-structure-node", "Controller", tlp="TLP:AMBER")

        made = mutations.register_arch_ref(
            store, _NoArchive(), assurance_node_id=node, arch_artifact_id=PROXY, ref_type="binds-to",
            elements=index,
        )

        assert isinstance(made, mutations.MutationOk), made
        assert [ref["arch_artifact_id"] for ref in store.list_arch_refs()] == [ORIGINAL_KEY]

    def test_an_ordinary_id_is_stored_as_given(self, store: Any, index: Any) -> None:
        node = store.create_node("control-structure-node", "Controller", tlp="TLP:AMBER")

        mutations.register_arch_ref(
            store, _NoArchive(), assurance_node_id=node, arch_artifact_id=LOCAL, ref_type="binds-to", elements=index,
        )

        assert [ref["arch_artifact_id"] for ref in store.list_arch_refs()] == ["REQ@1000000401.GarSrc"]


def _split_bindings(store: Any) -> tuple[str, str, str]:
    """An FMEA analysis whose control-structure node was bound by the proxy id (before binding resolved it) and
    whose failure mode was bound by the original id."""
    analysis = store.create_analysis("Requirement FMEA", "FMEA", tlp="TLP:AMBER")
    controller = store.create_node("control-structure-node", "Controller", tlp="TLP:AMBER", analysis_id=analysis)
    failure = store.create_node(
        "failure-mode", "Omitted", tlp="TLP:AMBER", analysis_id=analysis, failure_type="no-function",
    )
    store.register_arch_ref(controller, PROXY_KEY, "binds-to")
    store.register_arch_ref(failure, ORIGINAL_KEY, "binds-to")
    return analysis, controller, failure


class TestAStoredProxyIdReadsAsTheElement:
    def test_the_fmea_matrix_has_one_row_holding_the_failure_mode(self, store: Any, index: Any) -> None:
        analysis, _controller, failure = _split_bindings(store)

        matrix = matrix_of_analysis(
            analysis, store=store, policy=AssuranceExposurePolicy("TLP:RED", True), read_basis=lambda: _basis(index),
        )

        assert isinstance(matrix, AnalysisMatrix), matrix
        assert [row["element_id"] for row in matrix.rows] == [ORIGINAL_KEY]
        assert failure in str(matrix.rows[0])

    def test_coverage_counts_the_element_examined(self, store: Any, index: Any) -> None:
        _split_bindings(store)

        found = verify_store(store, basis=_basis(index))

        assert not [issue for issue in found.issues if "has no failure modes" in issue.message]

    def test_the_proxy_is_not_an_element_of_the_basis(self, index: Any) -> None:
        basis = _basis(index)

        assert PROXY_KEY not in basis.entities
        assert {(c["source"], c["target"]) for c in basis.connections} == {
            ("REQ@1000000401.GarSrc", ORIGINAL_KEY), (ORIGINAL_KEY, "REQ@1000000401.GarSrc"),
        }


class TestTheVerifier:
    def test_a_proxy_id_reference_is_reported_with_the_enterprise_id(self, store: Any, index: Any) -> None:
        _analysis, controller, _failure = _split_bindings(store)

        checked = dangling_arch_refs(store, index, visible_node_ids=frozenset({controller}))

        assert checked["proxied"] == 1
        [proxied] = checked["proxied_refs"]  # type: ignore[misc]
        assert (proxied["assurance_node_id"], proxied["enterprise_id"]) == (controller, ORIGINAL)
        assert checked["dangling"] == 0

    def test_only_within_the_callers_view(self, store: Any, index: Any) -> None:
        _split_bindings(store)

        checked = dangling_arch_refs(store, index, visible_node_ids=frozenset())

        assert (checked["proxied"], checked["proxied_refs"]) == (0, [])


def _tool(name: str) -> Any:
    return mcp_artifact_server.mcp_read._tool_manager._tools[name].fn  # noqa: SLF001


class TestMcpArchitectureReadsHandOutNoProxyId:
    def test_the_listing_holds_no_proxy(self, repo: Path) -> None:
        listed = _tool("artifact_query_list_artifacts")(repo_root=str(repo), repo_scope="engagement", limit=50)

        assert PROXY not in str(listed)
        assert LOCAL in [item["artifact_id"] for item in listed["items"]]

    def test_relation_ends_are_the_element_the_proxy_stands_for(self, repo: Path) -> None:
        found = _tool("artifact_query_find_connections_for")(LOCAL, repo_root=str(repo), repo_scope="engagement")

        rows = found["items"]
        assert len(rows) == 2
        assert PROXY not in str(found)
        assert ORIGINAL in str(found)

    def test_reading_a_relation_shows_both_ends_resolved(self, repo: Path, index: Any) -> None:
        [outgoing] = [c for c in index.list_connections() if c.source == PROXY]

        read = _tool("artifact_query_read_artifact")(outgoing.artifact_id, repo_root=str(repo), repo_scope="engagement")

        assert (read["source"], read["target"]) == (ORIGINAL, LOCAL)


def test_rest_shows_a_relations_source_as_the_element_too(index: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    from src.infrastructure.rest.routers import state

    monkeypatch.setattr(state, "whole_repo", lambda: index)
    [outgoing] = [c for c in index.list_connections() if c.source == PROXY]

    shown = state.connection_to_dict(outgoing, process_runtime_catalogs().connections.relationship_standing)

    assert (shown["source"], shown["target"]) == (ORIGINAL, LOCAL)
