"""A write's answer names no place on the machine that serves it — the two answers that are not a
`WriteResult` told through `_out` included.

`diagnostic_text` is how a surface tells what a write said: a place inside the repository relative to it,
any other not at all. Two answers were built past it. A layout write's (`LayoutPatchResult.as_answer`, the
arrange and layout-patch routes on REST and MCP) relayed "Rendered PNG: /srv/…/diagram-catalog/rendered/…",
and so did the envelope a model project's deletion answers with, for every diagram of another project it
redrew. The walks hold the class for every operation they reach (`tools/quality/local_paths_in_answers`);
these are the two it was found in, on fixtures of their own.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_layout_wire import ArrangeIntent
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.rendering.layout.diagram_geometry import stored_geometry
from src.infrastructure.write.artifact_write.diagram_layout_patch import LayoutPatchResult
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from src.infrastructure.write.artifact_write.types import WriteResult
from tests.support.rendered_pictures import RenderedModel, plantuml_available
from tools.quality.local_paths_in_answers import local_path_named_in

INTENTS = TypeAdapter(list[ArrangeIntent])


def _keys(model: RenderedModel, path: Path) -> list[str]:
    geometry = stored_geometry(parse_diagram_file(path), path.stem, model.repo, process_runtime_catalogs().ontology)
    return [str(row["key"]) for row in geometry["elements"]]  # type: ignore[index, union-attr]


def test_a_layout_write_tells_a_place_in_the_repository_relative_to_it(tmp_path: Path) -> None:
    rendered = tmp_path / "diagram-catalog" / "rendered" / "x.png"
    write = WriteResult(
        wrote=True, path=tmp_path / "diagram-catalog" / "diagrams" / "x.puml", artifact_id="DIA@1.x", content=None,
        warnings=[f"Rendered PNG: {rendered}"],
        verification={"issues": [{"severity": "error", "message": f"cannot read {rendered}"}]},
    )

    answer = LayoutPatchResult(write, {}, {}).as_answer(with_patch=False, roots=(tmp_path,))

    assert answer["warnings"] == ["Rendered PNG: diagram-catalog/rendered/x.png"]
    assert answer["errors"] == ["cannot read diagram-catalog/rendered/x.png"]


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_arranging_a_diagram_over_mcp_names_no_place_on_the_server(rendered_model: RenderedModel) -> None:
    model = rendered_model
    path = Path(model.scenes["top-to-bottom"].path)
    keys = _keys(model, path)[:2]

    answer = artifact_arrange_diagram(
        artifact_id=path.stem, dry_run=False, repo_root=str(model.repo),
        intents=INTENTS.validate_python([{"intent": "align", "keys": keys, "edge": "left"}]),
    )

    assert answer["wrote"] is True, answer
    assert local_path_named_in(json.dumps(answer), (str(model.repo), str(model.repo.resolve()))) is None
    # Said, and said as an address a reader can use: the picture's place in the repository.
    assert any(str(one).startswith("Rendered PNG: diagram-catalog/rendered/") for one in answer["warnings"])  # type: ignore[attr-defined]


def test_the_walks_check_reports_the_stretch_that_names_the_place_and_excuses_nothing(tmp_path: Path) -> None:
    """The question every walk asks of every answer. Its register of excused operations is empty and only
    shrinks: an answer that names a place on the server is fixed where it is told."""
    from tools.quality import local_paths_in_answers as check

    roots = (str(tmp_path),)
    said = check.finding("some_operation", f'{{"warnings": ["Rendered PNG: {tmp_path}/rendered/x.png"]}}', roots)

    assert said is not None and "some_operation" in said and "rendered/x.png" in said
    relative = '{"warnings": ["Rendered PNG: diagram-catalog/rendered/x.png"]}'
    assert check.finding("some_operation", relative, roots) is None
    assert check.LOCAL_PATH_ANSWERS == {}
    assert str(Path.home()) in check.serving_machine_roots()
