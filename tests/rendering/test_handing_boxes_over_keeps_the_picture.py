"""Handing a diagram's automatic boxes over to it leaves the picture exactly as it was (B200 4.3).

Unchecking a box switch writes the boxes drawn now down as the diagram's own. The owner's rule is that the
picture does not change — not that it holds the same boxes with the same members, which
`test_unchecking_a_box_switch_changes_nothing_drawn` holds, but that nothing moves. It did move: a box ruled by
layer was drawn without the hidden edge that stacks a computed layer box below the one before it, and an own
type box was drawn after its layer's canvas with its members taken out of it, so the canvas laid the rest out
as a different flow. *Setting Up a Workspace* turned from a wide picture into a tall one.

Held here over the model this repository keeps of itself, through the writes an author makes: every ArchiMate
diagram there whose body draws a computed box is redrawn as the generator draws it now, a box switch is turned
off through the edit every surface makes, and the geometry the layout read answers is compared before and
after — the canvas, every element's extent, and every box's label and extent. For each switch alone and for
both, drawn by PlantUML and with every element and box placed by a stored layout, where a computed box's
placement is kept under its rule and has to follow the box to the grouping it becomes.

Always on a copy: the model is never written. Nothing is counted — which diagrams there are and what they
draw is the model's to change.
"""

from __future__ import annotations

import shutil
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import TypeAdapter

from src.application.puml_alias_declarations import alias_declared_on
from src.domain.diagrams.layout.box_aliases import BoxKind, box_kind
from src.domain.diagrams.rendering_options import stated_options
from src.infrastructure.diagram_layout_wire import ArrangeIntent, LayoutPatch
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram, artifact_query_diagram_layout
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.rendered_pictures import plantuml_available

_MODEL = Path(__file__).resolve().parents[2] / "engagements" / "ENG-ARCH-REPO" / "architecture-repository"
_CATALOG = Path("diagram-catalog") / "diagrams"

pytestmark = pytest.mark.skipif(
    not plantuml_available() or not (_MODEL / _CATALOG).is_dir(),
    reason="plantuml.jar or the self-model diagram catalog is unavailable",
)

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


@pytest.fixture(scope="module")
def model_copy(tmp_path_factory: pytest.TempPathFactory) -> Callable[[str], Path]:
    """A copy of the model per case of the invariant, made when the first diagram asks for it: every diagram
    of a case is written in the same copy, and no case reads what another wrote."""
    copies: dict[str, Path] = {}

    def copy_for(case: str) -> Path:
        if case not in copies:
            root = tmp_path_factory.mktemp("handover") / "engagements" / "ENG-COPY" / "architecture-repository"
            shutil.copytree(_MODEL, root, ignore=shutil.ignore_patterns(".arch-repo", "tmp*.puml"))
            copies[case] = root
        return copies[case]

    return copy_for


def _picture(repo: Path, artifact_id: str) -> dict[str, object]:
    """What the layout read answers of the picture, without what names a box: a box handed over is the same
    box under a grouping's id where it had a rule's key."""
    read = artifact_query_diagram_layout(artifact_id, repo_root=str(repo))
    elements, boxes = read["elements"], read["boxes"]
    assert isinstance(elements, list) and isinstance(boxes, list)
    return {
        "canvas": read["canvas"],
        "elements": {one["key"]: one["extent"] for one in elements},
        "boxes": sorted((str(one["label"]), sorted(one["extent"].items())) for one in boxes),
    }


def _edited(repo: Path, artifact_id: str, options: dict[str, str]) -> dict[str, object]:
    answer = mcp.artifact_edit_diagram(
        artifact_id=artifact_id, repo_root=str(repo), rendering_options=options, dry_run=False,
    )
    assert answer["wrote"], answer
    return answer


def _placed(shape: dict[str, dict[str, float]]) -> dict[str, dict[str, int]]:
    extent = shape["extent"]
    return {"value": {
        "x": round(extent["left"]), "y": round(extent["top"]),
        "w": round(extent["right"] - extent["left"]), "h": round(extent["bottom"] - extent["top"]),
    }}


def _arranged(repo: Path, artifact_id: str, *, by_layout: bool) -> None:
    """The diagram arranged by PlantUML alone, or with every element and every box placed where it is drawn."""
    read = artifact_query_diagram_layout(artifact_id, repo_root=str(repo))
    if not by_layout:
        if "layout" in read:
            intent = TypeAdapter(ArrangeIntent).validate_python({"intent": "return_to_automatic"})
            given_back = artifact_arrange_diagram(
                artifact_id=artifact_id, intents=[intent], dry_run=False, repo_root=str(repo),
            )
            assert given_back["wrote"], given_back
        return
    elements, boxes = read["elements"], read["boxes"]
    assert isinstance(elements, list) and isinstance(boxes, list)
    patch = LayoutPatch.model_validate({
        "elements": {one["key"]: _placed(one) for one in elements},
        "boxes": {one["key"]: _placed(one) for one in boxes if one["kind"] != BoxKind.ELEMENT},
    })
    placed = artifact_arrange_diagram(artifact_id=artifact_id, patch=patch, dry_run=False, repo_root=str(repo))
    assert placed["wrote"], placed


def test_the_model_draws_automatic_boxes_to_hand_over() -> None:
    """The invariant below is held over something: were no diagram to qualify, it would pass by holding nothing."""
    assert _DIAGRAMS


@pytest.mark.parametrize("by_layout", [False, True], ids=["arranged-by-plantuml", "arranged-by-a-stored-layout"])
@pytest.mark.parametrize("off", sorted(_OFF))
@pytest.mark.parametrize("diagram", _DIAGRAMS, ids=lambda path: path.stem.rsplit(".", 1)[-1])
def test_handing_boxes_over_leaves_the_picture_as_it_was(
    diagram: Path, off: str, by_layout: bool, model_copy: Callable[[str], Path],
) -> None:
    repo = model_copy(f"{off}-{by_layout}")
    frontmatter = parse_diagram_file(repo / diagram).frontmatter
    artifact_id = str(frontmatter["artifact-id"])
    stated = stated_options(frontmatter)
    # Redrawn first, by an edit that changes nothing: a stored body may be older than the generator, and the
    # claim is about the switch, not about what else a redraw moves.
    _edited(repo, artifact_id, {"direction": stated.get("direction", "top_to_bottom")})
    _arranged(repo, artifact_id, by_layout=by_layout)
    before = _picture(repo, artifact_id)

    _edited(repo, artifact_id, _OFF[off])

    assert _picture(repo, artifact_id) == before
