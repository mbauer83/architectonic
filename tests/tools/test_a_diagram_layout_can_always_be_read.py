"""`artifact_query_diagram_layout` can be read however much a diagram draws: page by page, each inside the budget.

A diagram of three dozen elements with a stored layout answered more than one answer may hold, and the
refusal named nothing to narrow it by, so a diagram of that size could not be arranged over MCP at all.
Held here on a diagram this test writes — more elements than one answer holds, every one placed and every
relation routed — as a client is answered, through a session, where the response budget is applied:

* the read is walked to its end at the default page and a few rows at a time, no page refused;
* the pages together are the whole arrangement: every element, box and relation once, and every entry
  of the stored layout beside the row it is about;
* a stored entry naming nothing the diagram draws is a row of its own, so it is not lost;
* `fields` narrows a row, and a page too large to send is refused naming arguments the tool takes;
* the editor's read of the same diagram over REST, which carries every element's drawing and is not
  paged because an editor paints the picture whole, is answered too.
"""

from __future__ import annotations

import warnings
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.response_contract import CLASS_BUDGETS
from src.domain.paging import PageRequest
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.backend.response_size import ResponseBudget
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.mcp.artifact_mcp.layout_page import STORED_ONLY, arrangement_page
from src.infrastructure.mcp.artifact_mcp.layout_tools import arrangement_of, artifact_arrange_diagram
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from src.infrastructure.rendering.generate_static_includes import generate_static_includes
from src.infrastructure.rendering.layout.diagram_geometry import stored_geometry
from src.infrastructure.rest.routers import state as s
from src.infrastructure.rest.routers.diagrams.router import router as diagrams_router
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.api_app import build_api_app
from tests.support.diagram_layout_pages import whole_arrangement
from tests.support.mcp_client_session import answer_as_a_client
from tests.support.rendered_pictures import plantuml_available
from tests.support.rest_state import reset_state_for_test

pytestmark = pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")

#: Enough elements that the arrangement with its stored layout is more than one MCP answer may hold, and
#: the picture an editor reads of it more than a REST item's house budget.
_ELEMENTS = 64
_TOOL = "artifact_query_diagram_layout"


def _wrote(answer: dict[str, Any]) -> dict[str, Any]:
    assert answer["wrote"], answer
    return answer


@pytest.fixture(scope="module")
def wide(tmp_path_factory: pytest.TempPathFactory) -> Iterator[tuple[Path, str]]:
    """A repository holding one diagram of `_ELEMENTS` chained components, each placed and each relation routed."""
    base = tmp_path_factory.mktemp("wide-diagram")
    root = base / "engagements" / "ENG-T" / "architecture-repository"
    enterprise = base / "enterprise" / "architecture-repository"
    for repository in (root, enterprise):
        for directory in ("model", "docs", "diagram-catalog/diagrams"):
            (repository / directory).mkdir(parents=True)
    generate_static_includes(root)
    where = str(root)
    with warnings.catch_warnings():
        # A body this wide is past the size the renderer warns an author at, which is the point of it.
        warnings.filterwarnings("ignore", message="Generated PlantUML body is", category=UserWarning)
        diagram = _wide_diagram(where)
    with pytest.MonkeyPatch.context() as environment:
        environment.setenv("ARCH_MCP_MODEL_REPO_ROOT", where)
        environment.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
        yield root, diagram


def _wide_diagram(where: str) -> str:
    root = Path(where)
    ids = [
        str(_wrote(mcp.artifact_create_entity(
            artifact_type="application-component", name=f"Wide Part {number}",
            summary="One of many", dry_run=False, repo_root=where,
        ))["artifact_id"])
        for number in range(_ELEMENTS)
    ]
    for source, target in zip(ids, ids[1:], strict=False):
        _wrote(mcp.artifact_add_connection(
            source_entity=source, connection_type="archimate-serving", target_entity=target, dry_run=False,
            repo_root=where,
        ))
    diagram = str(_wrote(mcp.artifact_create_diagram(
        diagram_type="archimate-layered", name="Wide", entity_ids=ids, dry_run=False, repo_root=where,
    ))["artifact_id"])
    drawn = _arrangement(root, diagram)
    placed_and_routed = LayoutPatch.model_validate({
        "elements": {
            row["key"]: {"value": {"x": 40 + 320 * (index % 5), "y": 60 + 140 * (index // 5)}}
            for index, row in enumerate(drawn["elements"])
        },
        "relations": {
            row["key"]: {"value": {
                "from": {"side": "bottom", "at": 0.5}, "to": {"side": "top", "at": 0.5},
                "via": [[10 * index, 20 * index]],
            }}
            for index, row in enumerate(drawn["relations"])
        },
    })
    _wrote(artifact_arrange_diagram(artifact_id=diagram, dry_run=False, repo_root=where, patch=placed_and_routed))
    return diagram


def _arrangement(root: Path, diagram: str) -> dict[str, Any]:
    """The whole arrangement, as the geometry the pages are cut from states it."""
    store = context.repo_cached(context.roots_key([root]))
    record = store.get_diagram(diagram)
    assert record is not None
    parsed = parse_diagram_file(Path(record.path))
    return arrangement_of(stored_geometry(parsed, diagram, root, process_runtime_catalogs().ontology))


def _page(diagram: str, **arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_read, _TOOL, artifact_id=diagram, **arguments)
    assert "error" not in answer, f"a page was refused: {str(answer)[:600]}"
    return answer


def _pages(diagram: str, **arguments: object) -> list[dict[str, Any]]:
    pages = [_page(diagram, **arguments)]
    while pages[-1]["next_cursor"] is not None:
        pages.append(_page(diagram, **arguments, cursor=pages[-1]["next_cursor"]))
        assert pages[-1]["items"], "a page before the last held nothing"
    return pages


@pytest.mark.parametrize("arguments", [{}, {"limit": 7}], ids=["default-page", "seven-rows"])
def test_the_pages_together_are_the_whole_arrangement(wide: tuple[Path, str], arguments: dict[str, object]) -> None:
    root, diagram = wide
    expected = _arrangement(root, diagram)

    pages = _pages(diagram, **arguments)

    assert len(pages) > 1, "the diagram is larger than one page"
    read = whole_arrangement(pages)
    for listed in ("elements", "boxes", "relations"):
        assert sorted(read[listed], key=lambda row: row["key"]) == sorted(expected[listed], key=lambda row: row["key"])
    assert read["layout"] == expected["layout"], "every stored entry is beside the row it is about"
    assert pages[0]["total"] == sum(len(page["items"]) for page in pages)
    assert pages[0]["counts"] == {listed: len(expected[listed]) for listed in ("elements", "boxes", "relations")}
    assert all(page["revision"] == pages[0]["revision"] and page["canvas"] == expected["canvas"] for page in pages)


def test_a_page_states_only_the_stored_entries_of_its_own_rows(wide: tuple[Path, str]) -> None:
    _root, diagram = wide

    page = _page(diagram, limit=5)

    named = {row["key"] for row in page["items"]}
    assert len(named) == 5
    assert {key for entries in page["layout"].values() for key in entries} == named


def test_fields_narrow_a_row_and_keep_the_page(wide: tuple[Path, str]) -> None:
    _root, diagram = wide

    page = _page(diagram, limit=5, fields=["key", "part"])

    assert all(set(row) == {"key", "part"} for row in page["items"])
    assert page["next_cursor"] is not None and page["total"] > 5 and page["revision"]


def test_a_page_too_large_to_send_is_refused_naming_arguments_the_tool_takes(wide: tuple[Path, str]) -> None:
    _root, diagram = wide

    refused = answer_as_a_client(mcp_read, _TOOL, artifact_id=diagram, limit=200)

    assert refused["error"]["code"] == "response_too_large", "the whole diagram is more than one answer holds"
    assert refused["error"]["details"]["narrow_by"] == ["limit", "fields"]


def test_the_editor_reads_the_same_diagram_whole_over_rest(wide: tuple[Path, str]) -> None:
    root, diagram = wide
    s.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    try:
        app = build_api_app(diagrams_router)
        app.add_middleware(ResponseBudget)
        with TestClient(app) as served:
            answer = served.get(f"/api/diagrams/{diagram}/layout/geometry")
    finally:
        reset_state_for_test()

    assert answer.status_code == 200, answer.text[:600]
    assert len(answer.json()["elements"]) == _ELEMENTS
    assert len(answer.content) > CLASS_BUDGETS["item"].rest, "the fixture is past the house budget of an item"


def test_a_stored_entry_naming_nothing_drawn_is_a_row_of_its_own() -> None:
    arrangement = {
        "artifact_id": "ARC@1.a", "name": "Small", "canvas": {},
        "elements": [{"key": "APP@1.one", "label": "One", "extent": {}}], "boxes": [], "relations": [],
        "layout": {
            "grid": 10,
            "elements": {"APP@1.one": {"x": 1, "y": 2}, "APP@1.gone": {"x": 3, "y": 4}},
            "z": {"APP@1.gone": 2},
        },
    }

    first = arrangement_page(arrangement, PageRequest(limit=1), None)
    last = arrangement_page(arrangement, PageRequest(limit=1, cursor=str(first["next_cursor"])), None)

    assert first["layout"] == {"grid": 10, "elements": {"APP@1.one": {"x": 1, "y": 2}}}
    assert last["items"] == [{"part": STORED_ONLY, "key": "APP@1.gone", "sections": ["elements", "z"]}]
    assert last["layout"] == {"grid": 10, "elements": {"APP@1.gone": {"x": 3, "y": 4}}, "z": {"APP@1.gone": 2}}
    assert last["next_cursor"] is None and first["total"] == 2
