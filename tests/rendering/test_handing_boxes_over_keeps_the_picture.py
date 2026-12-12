"""Handing a diagram's automatic boxes over to it leaves the picture exactly as it was (B200 4.3).

Unchecking a box switch writes the boxes drawn now down as the diagram's own. The owner's rule is that the
picture does not change — not that it holds the same boxes with the same members, which
`test_unchecking_a_box_switch_changes_nothing_drawn` holds, but that nothing moves. It did move: a box ruled by
layer was drawn without the hidden edge that stacks a computed layer box below the one before it, and an own
type box was drawn after its layer's canvas with its members taken out of it, so the canvas laid the rest out
as a different flow. *Setting Up a Workspace* turned from a wide picture into a tall one.

Held here over the model this repository keeps of itself: every ArchiMate diagram there whose body draws a
computed box, for each switch alone and for both, comparing the geometry of the picture before and after —
the canvas, every element's extent, and every box's label and extent.

* **Arranged by PlantUML**: the diagram's stored composition is drawn with its boxes automatic and again
  with the switch turned, by the function every write draws a composition with.
* **Arranged by a stored layout**: through the writes an author makes, on a copy. Every element and box is
  placed where it is drawn, then the layer switch is turned off, then the type switch as well, then both are
  given back and the type switch is turned off alone; the layout read is compared at each step. A computed
  box's placement is kept under its rule and has to follow the box to the grouping it becomes.

The model is never written. Nothing is counted — which diagrams there are and what they draw is the model's
to change.
"""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from pathlib import Path

import pytest

from src.application.puml_alias_declarations import alias_declared_on
from src.domain.diagrams.layout.box_aliases import BoxKind, box_kind
from src.domain.diagrams.rendering_options import stated_options
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_body_ownership import stored_composition
from src.infrastructure.diagram_composition import DiagramComposition, RenderedComposition, render_composition
from src.infrastructure.diagram_layout_wire import LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.context import repo_cached, roots_key
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.rendering.layout.diagram_geometry import geometry_response
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.diagram_layout_pages import read_whole_layout
from tests.support.rendered_pictures import plantuml_available

_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"
_CATALOG = Path("diagram-catalog") / "diagrams"

pytestmark = pytest.mark.skipif(
    not plantuml_available() or not (_MODEL / _CATALOG).is_dir(),
    reason="plantuml.jar or the self-model diagram catalog is unavailable",
)

_AUTOMATIC = {"layer_boxes": "automatic", "type_boxes": "automatic"}
_OFF = {
    "layer": {"layer_boxes": "own"},
    "type": {"type_boxes": "own"},
    "both": {"layer_boxes": "own", "type_boxes": "own"},
}
_COMPUTED = (BoxKind.DOMAIN, BoxKind.TYPE)


def _draws_a_computed_box(path: Path) -> bool:
    """Whether the stored body of an ArchiMate diagram declares a box the renderer computed."""
    parsed = parse_diagram_file(path)
    if not str(parsed.frontmatter.get("diagram-type", "")).startswith("archimate"):
        return False
    declared = (alias_declared_on(line) for line in parsed.puml_body.splitlines())
    return any(one is not None and box_kind(one.alias, element_aliases=()) in _COMPUTED for one in declared)


def _diagrams_with_automatic_boxes() -> list[Path]:
    if not (_MODEL / _CATALOG).is_dir():
        return []
    return [
        path.relative_to(_MODEL) for path in sorted((_MODEL / _CATALOG).rglob("*.puml"))
        if not path.name.startswith("tmp") and _draws_a_computed_box(path)
    ]


_DIAGRAMS = _diagrams_with_automatic_boxes()
_each_diagram = pytest.mark.parametrize("diagram", _DIAGRAMS, ids=lambda path: path.stem.rsplit(".", 1)[-1])


@pytest.fixture(scope="module")
def model_copy(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the model: what is drawn is drawn against it, and what is written is written in it."""
    root = tmp_path_factory.mktemp("handover") / "engagements" / "ENG-COPY" / "architecture-repository"
    shutil.copytree(_MODEL, root, ignore=shutil.ignore_patterns(".arch-repo", "tmp*.puml"))
    return root


def _picture(read: Mapping[str, object]) -> dict[str, object]:
    """What a geometry read answers of the picture, without what names a box: a box handed over is the same
    box under a grouping's id where it had a rule's key."""
    elements, boxes = read["elements"], read["boxes"]
    assert isinstance(elements, list) and isinstance(boxes, list)
    return {
        "canvas": read["canvas"],
        "elements": {one["key"]: one["extent"] for one in elements},
        "boxes": sorted((str(one["label"]), sorted(one["extent"].items())) for one in boxes),
    }


def _within_a_unit(now: object, was: object) -> bool:
    """Whether two pictures `_picture` read are the same to under one unit at every coordinate.

    The read answers the picture as its stored layout arranges it, and a layout states whole units: a box
    fitted at 199.5 and handed over is stated at 199 or 200, and is drawn there. That is the picture as it was."""
    if isinstance(now, dict) and isinstance(was, dict):
        return now.keys() == was.keys() and all(_within_a_unit(now[key], was[key]) for key in now)
    if isinstance(now, list | tuple) and isinstance(was, list | tuple):
        return len(now) == len(was) and all(_within_a_unit(a, b) for a, b in zip(now, was, strict=True))
    if isinstance(now, int | float) and isinstance(was, int | float):
        return abs(now - was) < 1
    return now == was


def test_the_model_draws_automatic_boxes_to_hand_over() -> None:
    """The invariant below is held over something: were no diagram to qualify, it would pass by holding nothing."""
    assert _DIAGRAMS


@pytest.mark.parametrize("off", sorted(_OFF))
@_each_diagram
def test_handing_boxes_over_leaves_the_picture_plantuml_arranges_as_it_was(
    diagram: Path, off: str, model_copy: Path,
) -> None:
    # What the diagram states is read from the model itself: the copy's file may be mid-way through the
    # writes of the test below.
    frontmatter = dict(parse_diagram_file(_MODEL / diagram).frontmatter)
    artifact_id = str(frontmatter["artifact-id"])
    unarranged = {key: value for key, value in frontmatter.items() if key != "layout"}
    repo, ontology = repo_cached(roots_key([model_copy])), process_runtime_catalogs().ontology
    composition = stored_composition(frontmatter)
    automatic = {**stated_options(frontmatter), **_AUTOMATIC}
    handed_over = composition.model_copy(update={"rendering_options": {**automatic, **_OFF[off]}})

    def drawn(body: DiagramComposition, rendered: RenderedComposition) -> dict[str, object]:
        statements = {**unarranged, **rendered.statements(body), "rendering-options": body.rendering_options}
        return _picture(geometry_response(rendered.puml, artifact_id, statements, model_copy, ontology, generated=True))

    as_computed = composition.model_copy(update={"rendering_options": automatic})
    before = render_composition(as_computed, repo=repo, repo_root=model_copy)
    after = render_composition(handed_over, repo=repo, repo_root=model_copy, switches_from=automatic)

    assert drawn(handed_over, after) == drawn(as_computed, before)


def _edited(repo: Path, artifact_id: str, options: Mapping[str, str]) -> dict[str, object]:
    answer = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, repo_root=str(repo), rendering_options=dict(options), dry_run=False,
    )
    assert answer["wrote"], answer
    return _picture(read_whole_layout(artifact_id, repo_root=str(repo)))


def _placed(shape: dict[str, dict[str, float]]) -> dict[str, dict[str, int]]:
    extent = shape["extent"]
    return {"value": {
        "x": round(extent["left"]), "y": round(extent["top"]),
        "w": round(extent["right"] - extent["left"]), "h": round(extent["bottom"] - extent["top"]),
    }}


def _arranged_as_drawn(repo: Path, artifact_id: str) -> dict[str, object]:
    """The diagram with every element and every box placed by its layout where it is drawn; its picture."""
    read = read_whole_layout(artifact_id, repo_root=str(repo))
    elements, boxes = read["elements"], read["boxes"]
    assert isinstance(elements, list) and isinstance(boxes, list)
    patch = LayoutPatch.model_validate({
        "elements": {one["key"]: _placed(one) for one in elements},
        "boxes": {one["key"]: _placed(one) for one in boxes if one["kind"] != BoxKind.ELEMENT},
    })
    placed = artifact_arrange_diagram(artifact_id=artifact_id, patch=patch, dry_run=False, repo_root=str(repo))
    assert placed["wrote"], placed
    return _picture(read_whole_layout(artifact_id, repo_root=str(repo)))


@_each_diagram
def test_handing_boxes_over_leaves_the_picture_a_stored_layout_arranges_as_it_was(
    diagram: Path, model_copy: Path,
) -> None:
    artifact_id = str(parse_diagram_file(model_copy / diagram).frontmatter["artifact-id"])
    # Redrawn first, with its boxes automatic: a stored body may be older than the generator, and the claim
    # is about the switch, not about what else a redraw moves.
    _edited(model_copy, artifact_id, _AUTOMATIC)
    before = _arranged_as_drawn(model_copy, artifact_id)

    assert _within_a_unit(_edited(model_copy, artifact_id, _OFF["layer"]), before), "the layer boxes handed over"
    assert _within_a_unit(_edited(model_copy, artifact_id, _OFF["type"]), before), "the type boxes handed over as well"
    assert _within_a_unit(_edited(model_copy, artifact_id, _AUTOMATIC), before), "both given back"
    assert _within_a_unit(_edited(model_copy, artifact_id, _OFF["type"]), before), "the type boxes handed over alone"
