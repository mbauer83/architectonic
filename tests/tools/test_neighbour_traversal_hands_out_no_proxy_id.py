"""A neighbourhood names a promoted element by its original id, never by its proxy's.

Old behaviour: promotion leaves the engagement a `global-artifact-reference` proxy with an id of its own and moves
the engagement's relations to it. The connection reads already show such an end as the enterprise element, but the
neighbour traversals — REST `/api/entities/{id}/neighbors` (and a diagram construct's), MCP
`artifact_query_find_neighbors` and the CLI `neighbors` — listed the proxy's id, direct and derived, so a caller
following a neighbourhood was handed the id the assurance store does not use.

Now every one of them presents the enterprise id, through the one reader of a proxy
(`modeling.enterprise_reference`), and REST and MCP answer the same neighbourhood.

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
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router
from tests.support.api_app import build_api_app

COMPONENT = "APP@1000000601.NbrSrc.ordering"
FUNCTION = "FNC@1000000602.NbrFnc.take-order"
ORIGINAL = "SRV@1000000603.NbrTgt.order-service"
PROXY = "GAR@1000000604.NbrPrx.order-service"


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
        f"---\nartifact-id: {PROXY}\nartifact-type: global-artifact-reference\nname: Order Service\n"
        f"version: 0.1.0\nstatus: active\nlast-updated: '2026-01-01'\nglobal-artifact-id: {ORIGINAL}\n"
        "global-artifact-type: entity\nglobal-artifact-entity-type: application-service\n---\n\n"
        f"<!-- §content -->\n\n## Order Service\n\nEngagement-repo proxy for promoted entity `{ORIGINAL}`.\n"
    )


def _outgoing_md(source_id: str, conn_type: str, target_id: str) -> str:
    return (
        f"---\nsource-entity: {source_id}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n---\n\n"
        f"<!-- §connections -->\n\n### {conn_type} → {target_id}\n"
    )


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    """An engagement where a component is assigned a function that realizes the proxy of a promoted service."""
    root = tmp_path / "engagements" / "ENG-NBR" / "architecture-repository"
    application = root / "model/application"
    _write(application / "application-component" / f"{COMPONENT}.md",
           _entity_md(COMPONENT, "application-component", "Ordering"))
    _write(application / "application-function" / f"{FUNCTION}.md",
           _entity_md(FUNCTION, "application-function", "Take Order"))
    _write(root / "model/common/global-artifact-reference" / f"{PROXY}.md", _proxy_md())
    _write(application / "application-component" / f"{COMPONENT}.outgoing.md",
           _outgoing_md(COMPONENT, "archimate-assignment", FUNCTION))
    _write(application / "application-function" / f"{FUNCTION}.outgoing.md",
           _outgoing_md(FUNCTION, "archimate-realization", PROXY))
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


@pytest.fixture()
def rest(repo: Path) -> Iterator[TestClient]:
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.dependencies import runtime_catalogs_dependency

    index = shared_artifact_index([repo])
    index.refresh()
    gui_state.init_state(ArtifactRepository(index, scope=UNRESTRICTED), repo, None)
    app = build_api_app(router)
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: build_runtime_catalogs(get_module_registry())
    yield TestClient(app)
    _served.serve_none()


def _mcp_neighbours(repo: Path, entity_id: str, **options: Any) -> dict[str, Any]:
    tool = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_find_neighbors"].fn  # noqa: SLF001
    return dict(tool(entity_id=entity_id, repo_root=str(repo), repo_scope="engagement", **options))


class TestDirect:
    def test_rest_names_the_promoted_element_by_its_original_id(self, rest: TestClient) -> None:
        answer = rest.get(f"/api/entities/{FUNCTION}/neighbors").json()

        assert answer["hops"] == {"1": sorted([COMPONENT, ORIGINAL])}

    def test_mcp_names_it_so_too_and_answers_as_rest_does(self, rest: TestClient, repo: Path) -> None:
        for start, hops in ((FUNCTION, 1), (COMPONENT, 2)):
            answer = _mcp_neighbours(repo, start, max_hops=hops)
            served = rest.get(f"/api/entities/{start}/neighbors", params={"max_hops": hops}).json()

            assert PROXY not in str(answer), start
            assert answer["neighbors"] == served["hops"], start
        assert ORIGINAL in answer["neighbors"]["2"]

    def test_a_traversal_started_at_the_proxy_names_the_element(self, repo: Path) -> None:
        answer = _mcp_neighbours(repo, PROXY)

        assert answer["entity_id"] == ORIGINAL
        assert answer["neighbors"] == {"1": [FUNCTION]}


class TestDerived:
    def test_no_derived_end_is_a_proxy_id(self, rest: TestClient, repo: Path) -> None:
        """A guard rather than a regression: the derivation composes nothing onto or through a proxy (its type is
        not an ontology type), so no derived row ends at one today; this holds the two surfaces to that."""
        mcp_rows = _mcp_neighbours(repo, COMPONENT, traversal="derived", max_hops=2)["neighbors"]["derived"]
        rest_rows = rest.get(f"/api/entities/{COMPONENT}/neighbors?traversal=derived&max_hops=2").json()["neighbors"]

        assert mcp_rows == rest_rows
        assert PROXY not in str(rest_rows)


def test_the_cli_names_the_original_id(repo: Path, capsys: pytest.CaptureFixture[str]) -> None:
    from src.infrastructure.cli.artifact_query_cli import _print_neighbors

    index = shared_artifact_index([repo])
    index.refresh()

    _print_neighbors(ArtifactRepository(index, scope=UNRESTRICTED), entity_id=FUNCTION, max_hops=1, conn_type=None)

    printed = capsys.readouterr().out
    assert ORIGINAL in printed and PROXY not in printed
