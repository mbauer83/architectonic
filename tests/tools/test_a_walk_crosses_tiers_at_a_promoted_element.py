"""A neighbour walk reads a promoted element as one element at every step, and for a scoped reader too.

Old behaviour, two ways:
- a reader whose scope is limited to spaces walked the relations as stored (`ScopedRelations` over
  `list_connections`), so the neighbours of a promoted element missed the relations its engagement holds at the
  proxy, and the neighbours of an engagement element named the proxy's id;
- a multi-hop walk started at the element's proxies as well as at the element, but stepped from an element it only
  passed through by the stored ends, so it stopped at the proxy and did not reach the other tier.

Now both walk through the element reading of `artifact_index.element_view` (a proxy is the element `proxied_targets`
says it stands for): a step from an element reads what is related to it in either tier.

The fixture is the engagement of `test_a_promoted_element_reads_as_one_element` — a component assigned a function
that realizes the proxy of a requirement promoted to the enterprise — with an enterprise goal the requirement
realizes. Every repository is a scratch one under the test's own directory.
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED, Readable, VisibilityScope
from src.infrastructure.artifact_index import as_elements, shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import _served
from src.infrastructure.rest.routers import state as gui_state
from src.infrastructure.rest.routers.connections.router import router as connections_router
from src.infrastructure.rest.routers.entities.router import router as entities_router
from tests.support.api_app import build_api_app
from tests.tools.test_a_promoted_element_reads_as_one_element import (
    COMPONENT,
    FUNCTION,
    ORIGINAL,
    PROXY,
    _entity_md,
    _outgoing_md,
    _write,
    roots,  # noqa: F401 — the fixture this file's fixture extends
)

GOAL = "GOL@1000000605.NbrGol.serve-customers-online"

#: A reader limited to spaces: every entity and relation of both tiers, but not UNRESTRICTED.
SPACES = VisibilityScope.of(
    Readable(tier, kind) for tier in ("engagement", "enterprise") for kind in ("entity", "connection")
)


@pytest.fixture()
def crossing(roots: tuple[Path, Path]) -> tuple[Path, Path]:  # noqa: F811
    """The engagement of `roots`, with an enterprise goal the promoted requirement realizes."""
    _engagement, enterprise = roots
    goals = enterprise / "model/motivation/goal"
    _write(goals / f"{GOAL}.md", _entity_md(GOAL, "goal", "Serve customers online"))
    _write(enterprise / "model/motivation/requirement" / f"{ORIGINAL}.outgoing.md",
           _outgoing_md(ORIGINAL, "archimate-realization", GOAL))
    return roots


@pytest.fixture()
def repo(crossing: tuple[Path, Path]) -> ArtifactRepository:
    index = shared_artifact_index(list(crossing))
    index.refresh()
    return ArtifactRepository(as_elements(index), scope=UNRESTRICTED)


@pytest.fixture()
def rest(crossing: tuple[Path, Path], repo: ArtifactRepository) -> Iterator[TestClient]:
    from src.infrastructure.app_bootstrap import build_runtime_catalogs, get_module_registry
    from src.infrastructure.rest.dependencies import runtime_catalogs_dependency

    gui_state.init_state(repo, crossing[0], crossing[1])
    app = build_api_app(connections_router, entities_router)
    app.dependency_overrides[runtime_catalogs_dependency] = lambda: build_runtime_catalogs(get_module_registry())
    yield TestClient(app)
    _served.serve_none()


def _mcp_neighbours(entity_id: str, max_hops: int) -> dict[str, Any]:
    fn = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_find_neighbors"].fn  # noqa: SLF001
    return dict(fn(repo_scope="both", entity_id=entity_id, max_hops=max_hops)["neighbors"])


def _sorted(hops: dict[str, set[str]]) -> dict[str, list[str]]:
    return {hop: sorted(ids) for hop, ids in hops.items()}


class TestASpaceScopedReader:
    def test_the_neighbours_of_a_promoted_element_include_the_engagements_relations(
        self, repo: ArtifactRepository,
    ) -> None:
        scoped = repo.read_as(SPACES)

        assert _sorted(scoped.find_neighbors(ORIGINAL, max_hops=1)) == {"1": sorted([FUNCTION, GOAL])}

    def test_no_neighbourhood_names_a_proxy(self, repo: ArtifactRepository) -> None:
        scoped = repo.read_as(SPACES)

        for start in (FUNCTION, COMPONENT, GOAL, PROXY):
            assert PROXY not in str(scoped.find_neighbors(start, max_hops=3)), start

    def test_the_scoped_walk_is_the_unscoped_one_where_the_scope_hides_nothing(
        self, repo: ArtifactRepository,
    ) -> None:
        scoped = repo.read_as(SPACES)

        for start in (FUNCTION, COMPONENT, GOAL, ORIGINAL):
            assert scoped.find_neighbors(start, max_hops=3) == repo.find_neighbors(start, max_hops=3), start


class TestATwoHopWalk:
    def test_it_passes_through_an_intermediate_promoted_element_into_the_enterprise(self, rest: TestClient) -> None:
        served = rest.get(f"/api/entities/{FUNCTION}/neighbors", params={"max_hops": 2}).json()["hops"]

        assert served == {"1": sorted([COMPONENT, ORIGINAL]), "2": [GOAL]}
        assert _mcp_neighbours(FUNCTION, 2) == served

    def test_it_passes_through_it_from_the_enterprise_into_the_engagement(self, rest: TestClient) -> None:
        served = rest.get(f"/api/entities/{GOAL}/neighbors", params={"max_hops": 3}).json()["hops"]

        assert served == {"1": [ORIGINAL], "2": [FUNCTION], "3": [COMPONENT]}
        assert _mcp_neighbours(GOAL, 3) == served

    def test_a_scoped_reader_walks_it_too(self, repo: ArtifactRepository) -> None:
        scoped = repo.read_as(SPACES)

        assert _sorted(scoped.find_neighbors(COMPONENT, max_hops=3)) == {
            "1": [FUNCTION], "2": [ORIGINAL], "3": [GOAL]}


#: A reader of the engagement alone: the proxy is theirs to read, the enterprise original it stands for is not.
ENGAGEMENT_ONLY = VisibilityScope.of(Readable("engagement", kind) for kind in ("entity", "connection"))


class TestAReaderWhoCannotReadTheOriginal:
    """Old behaviour: the walk named a visible proxy by its original's id even where the reader could not read the
    original — an enterprise element named to a reader of the engagement alone. Now a proxy is read as its original
    only where the reader reads the original; otherwise it is the element the reader sees, the proxy."""

    def test_no_neighbourhood_names_an_element_the_reader_cannot_read(self, repo: ArtifactRepository) -> None:
        scoped = repo.read_as(ENGAGEMENT_ONLY)

        for start in (FUNCTION, COMPONENT, PROXY):
            named = {found for hop in scoped.find_neighbors(start, max_hops=3).values() for found in hop}
            assert named and all(scoped.get_entity(found) is not None for found in named), (start, named)
            assert ORIGINAL not in named and GOAL not in named, start

    def test_the_proxy_stands_in_for_the_original_it_cannot_name(self, repo: ArtifactRepository) -> None:
        scoped = repo.read_as(ENGAGEMENT_ONLY)

        assert _sorted(scoped.find_neighbors(FUNCTION, max_hops=1)) == {"1": sorted([COMPONENT, PROXY])}
