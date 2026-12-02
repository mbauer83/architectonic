"""A promoted element is read as one element, by its original id, with the relations its engagement holds at its proxy.

Old behaviour: promotion moves an element to the enterprise repository under its original id and leaves the
engagement a `global-artifact-reference` proxy with an id of its own, at which the engagement's relations to the
element are stored. Reading the element by its original id — which every surface hands out — asked each store by
that id, so it missed every relation held at the proxy: its connections, its neighbours, its context, and every
viewpoint over it. A read from the other end listed the proxy's id.

Now the repository a reader is served (`as_elements` over the combined index) reads the element with its proxies'
relations and presents every proxy end as the element; a read by an explicit set of ids keeps the caller's spelling,
so a diagram that draws the proxy keeps its relations. The write path's registry still sees the ends as stored.

Every repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.artifact_index import as_elements, shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rendering.diagram_selection import connections_among
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app

COMPONENT = "APP@1000000601.NbrSrc.ordering"
FUNCTION = "FNC@1000000602.NbrFnc.take-order"
ORIGINAL = "REQ@1000000603.NbrTgt.take-orders-online"
PROXY = "GAR@1000000604.NbrPrx.take-orders-online"
REALIZATION = "FNC@1000000602.NbrFnc---GAR@1000000604.NbrPrx@@archimate-realization"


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
        f"---\nartifact-id: {PROXY}\nartifact-type: global-artifact-reference\nname: Take orders online\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\nglobal-artifact-id: {ORIGINAL}\n"
        "global-artifact-type: entity\nglobal-artifact-entity-type: requirement\n---\n\n"
        f"<!-- §content -->\n\n## Take orders online\n\nEngagement-repo proxy for promoted entity `{ORIGINAL}`.\n"
    )


def _outgoing_md(source_id: str, conn_type: str, target_id: str) -> str:
    return (
        f"---\nsource-entity: {source_id}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n"
        f"<!-- §connections -->\n\n### {conn_type} → {target_id}\n"
    )


@pytest.fixture()
def roots(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> tuple[Path, Path]:
    """An engagement where a component is assigned a function that realizes the proxy of a requirement promoted to
    the enterprise repository."""
    engagement = tmp_path / "engagements" / "ENG-NBR" / "architecture-repository"
    application = engagement / "model/application"
    _write(application / "application-component" / f"{COMPONENT}.md",
           _entity_md(COMPONENT, "application-component", "Ordering"))
    _write(engagement / "model/common/function" / f"{FUNCTION}.md", _entity_md(FUNCTION, "function", "Take Order"))
    _write(engagement / "model/common/global-artifact-reference" / f"{PROXY}.md", _proxy_md())
    _write(application / "application-component" / f"{COMPONENT}.outgoing.md",
           _outgoing_md(COMPONENT, "archimate-assignment", FUNCTION))
    _write(engagement / "model/common/function" / f"{FUNCTION}.outgoing.md",
           _outgoing_md(FUNCTION, "archimate-realization", PROXY))
    (engagement / "diagram-catalog" / "diagrams").mkdir(parents=True)
    enterprise = tmp_path / "enterprise-repository"
    _write(enterprise / "model/motivation/requirement" / f"{ORIGINAL}.md",
           _entity_md(ORIGINAL, "requirement", "Take orders online"))
    monkeypatch.setattr(
        "src.infrastructure.mcp.artifact_mcp.context.resolve_workspace_repo_roots",
        lambda _start=None: (engagement.resolve(), enterprise.resolve()),
    )
    return engagement, enterprise


@pytest.fixture()
def repo(roots: tuple[Path, Path]) -> ArtifactRepository:
    index = shared_artifact_index(list(roots))
    index.refresh()
    return ArtifactRepository(as_elements(index), scope=UNRESTRICTED)


@pytest.fixture()
def rest(roots: tuple[Path, Path], repo: ArtifactRepository) -> Iterator[TestClient]:
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.dependencies import runtime_catalogs_dependency

    gui_state.init_state(repo, roots[0], roots[1])
    app = build_api_app(connections_router, entities_router)
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: build_runtime_catalogs(get_module_registry())
    yield TestClient(app)
    _served.serve_none()


def _mcp(tool: str, repo_scope: str = "both", **arguments: Any) -> dict[str, Any]:
    fn = mcp_artifact_server.mcp_read._tool_manager._tools[tool].fn  # noqa: SLF001
    return dict(fn(repo_scope=repo_scope, **arguments))


def _ends(rows: list[dict[str, Any]]) -> set[tuple[str, str]]:
    return {(str(row["source"]), str(row["target"])) for row in rows}


class TestTheElementsOwnRelations:
    def test_rest_lists_the_relation_held_at_the_proxy_under_the_original_id(self, rest: TestClient) -> None:
        rows = rest.get("/api/connections", params={"entity_id": ORIGINAL}).json()["items"]

        assert _ends(rows) == {(FUNCTION, ORIGINAL)}

    def test_mcp_lists_it_too(self, rest: TestClient) -> None:
        rows = _mcp("artifact_query_find_connections_for", entity_id=ORIGINAL)["items"]

        assert _ends(rows) == {(FUNCTION, ORIGINAL)}

    def test_the_elements_context_holds_and_counts_it(self, rest: TestClient) -> None:
        context = rest.get(f"/api/entities/{ORIGINAL}/context").json()
        detail = rest.get(f"/api/entities/{ORIGINAL}").json()

        assert _ends(context["connections"]["inbound"]) == {(FUNCTION, ORIGINAL)}
        assert context["counts"]["conn_in"] == 1
        assert detail["conn_in"] == 1

    def test_a_read_from_the_other_end_names_the_element(self, rest: TestClient) -> None:
        rows = rest.get("/api/connections", params={"entity_id": FUNCTION}).json()["items"]

        assert (FUNCTION, ORIGINAL) in _ends(rows)
        assert PROXY not in {end for pair in _ends(rows) for end in pair}


class TestNeighbours:
    def test_rest_and_mcp_reach_the_engagement_from_the_original_id(self, rest: TestClient) -> None:
        served = rest.get(f"/api/entities/{ORIGINAL}/neighbors", params={"max_hops": 2}).json()["hops"]
        answer = _mcp("artifact_query_find_neighbors", entity_id=ORIGINAL, max_hops=2)["neighbors"]

        assert served == {"1": [FUNCTION], "2": [COMPONENT]}
        assert answer == served

    def test_no_neighbourhood_names_the_proxy(self, rest: TestClient) -> None:
        for start in (FUNCTION, COMPONENT):
            served = rest.get(f"/api/entities/{start}/neighbors", params={"max_hops": 2}).json()["hops"]
            answer = _mcp("artifact_query_find_neighbors", entity_id=start, max_hops=2)

            assert ORIGINAL in str(served) and PROXY not in str(served), start
            assert answer["neighbors"] == served, start

    def test_a_read_of_the_engagement_alone_names_the_element_too(self, rest: TestClient) -> None:
        """One tier holds the proxy without the element: there is nothing to walk from, but the proxy is named as
        the element all the same."""
        answer = _mcp("artifact_query_find_neighbors", repo_scope="engagement", entity_id=FUNCTION)

        assert answer["neighbors"] == {"1": sorted([COMPONENT, ORIGINAL])}

    def test_a_traversal_started_at_the_proxy_is_the_elements(self, rest: TestClient) -> None:
        answer = _mcp("artifact_query_find_neighbors", entity_id=PROXY)

        assert answer["entity_id"] == ORIGINAL
        assert answer["neighbors"] == {"1": [FUNCTION]}


def test_a_viewpoint_over_the_element_includes_what_depends_on_it_in_the_engagement(rest: TestClient) -> None:
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.routers.viewpoints.router import fresh_viewpoints_runtime_catalogs_dependency
    from src.infrastructure.rest.routers.viewpoints.router import router as viewpoints_router

    app = build_api_app(viewpoints_router)
    app.dependency_overrides[fresh_viewpoints_runtime_catalogs_dependency] = (
        lambda: build_runtime_catalogs(get_module_registry())
    )
    result = TestClient(app).post(
        "/api/viewpoints/execute", json={"slug": "element-dependents", "parameters": {"anchor": ORIGINAL}},
    ).json()

    found = {entity["id"] for entity in result["entities"]}
    assert {ORIGINAL, COMPONENT} <= found
    assert PROXY not in str(result)


class TestAnExplicitSetKeepsTheCallersSpelling:
    def test_a_diagram_drawing_the_proxy_keeps_its_relation_under_the_proxy(self, repo: ArtifactRepository) -> None:
        rows = repo.candidate_connections_for_entities([FUNCTION, PROXY])

        assert connections_among(repo, [FUNCTION, PROXY]) == [REALIZATION]
        assert _ends([dict(row) for row in rows if row["artifact_id"] == REALIZATION]) == {(FUNCTION, PROXY)}

    def test_a_graph_naming_the_original_finds_the_relation_under_the_original(
        self, rest: TestClient, repo: ArtifactRepository,
    ) -> None:
        among = rest.get("/api/connections/among", params={"entity_ids": f"{FUNCTION},{ORIGINAL}"}).json()["items"]

        assert connections_among(repo, [FUNCTION, ORIGINAL]) == [REALIZATION]
        assert _ends(among) == {(FUNCTION, ORIGINAL)}


def test_the_write_paths_registry_sees_the_ends_as_stored(roots: tuple[Path, Path]) -> None:
    """Writers rebuild an owned connection's id from its ends, so they read the combined index itself."""
    registry = ArtifactRegistry(shared_artifact_index(list(roots)))

    stored = registry.find_connections_for(FUNCTION, conn_type="archimate-realization")

    assert {(c.source, c.target) for c in stored} == {(FUNCTION, PROXY)}
    assert registry.find_connections_for(ORIGINAL) == []


def test_the_cli_names_the_original_id(repo: ArtifactRepository, capsys: pytest.CaptureFixture[str]) -> None:
    from src.infrastructure.cli.artifact_query_cli import _print_neighbors

    _print_neighbors(repo, entity_id=FUNCTION, max_hops=1, conn_type=None)

    printed = capsys.readouterr().out
    assert ORIGINAL in printed and PROXY not in printed
