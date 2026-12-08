"""A box's ordering edges are drawn only where no flow already orders its members, and each once. [B208b]

The generator orders the members of a box by hidden edges along the flow between them. It also drew a hidden
edge between two members a drawn flow edge already joins, and around a junction drew one edge twice. With
orthogonal lines and a relation into the box from outside, GraphViz 2.43's router crashed on those
duplicates (`maze.c` `chkSgraph`) and PlantUML drew its error picture: the canvas "top-to-bottom" scene did,
once its first relation was dropped. Old behaviour: the line builder emitted `F -[hidden]down- J` beside the
flow `F ..> J`, and `J -[hidden]down- G` twice.
"""

from __future__ import annotations

from collections import Counter

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rendering._diagram_layout import build_nested_layout_lines
from src.infrastructure.rendering.drawn_crash import is_error_picture
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.rendered_pictures import DIAGRAM_TYPE, RenderedModel, plantuml_available


def _hidden_pairs(lines: list[str]) -> list[frozenset[str]]:
    return [frozenset((parts[0], parts[2])) for line in lines if "[hidden]" in line for parts in [line.split()]]


def _chain(flow_edges: list[tuple[str, str]]) -> list[str]:
    return build_nested_layout_lines(
        child_aliases=["F", "J", "G", "H"], flow_edges=flow_edges, junction_aliases={"J"},
        main_axis="down", branch_axis="right", indent="",
    )


def test_a_junction_chain_draws_no_hidden_edge_beside_a_flow_edge() -> None:
    flows = [("F", "J"), ("J", "G"), ("J", "H")]

    hidden = _hidden_pairs(_chain(flows))

    assert not {frozenset(flow) for flow in flows} & set(hidden), hidden


def test_a_flow_drawn_against_the_order_still_joins_its_two_members() -> None:
    hidden = _hidden_pairs(_chain([("J", "F"), ("J", "G"), ("J", "H")]))

    assert frozenset(("F", "J")) not in hidden, hidden


def test_no_hidden_edge_is_drawn_twice() -> None:
    lines = build_nested_layout_lines(
        child_aliases=["A", "J", "B", "C"], flow_edges=[("A", "J"), ("J", "B"), ("J", "C")],
        junction_aliases={"J"}, main_axis="down", branch_axis="right", indent="",
    )

    assert [pair for pair, count in Counter(_hidden_pairs(lines)).items() if count > 1] == []


def test_members_no_flow_joins_are_still_ordered() -> None:
    lines = build_nested_layout_lines(
        child_aliases=["A", "B", "C"], flow_edges=[("A", "B")], junction_aliases=set(),
        main_axis="down", branch_axis="right", indent="",
    )

    assert frozenset(("B", "C")) in _hidden_pairs(lines)
    assert frozenset(("A", "B")) not in _hidden_pairs(lines)


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_the_scene_that_crashed_is_drawn(rendered_model: RenderedModel) -> None:
    """The canvas "top-to-bottom" scene after dropping its first relation: orthogonal lines (the ArchiMate
    includes' own), flow into a box of functions from outside, and a junction inside it."""
    path = rendered_model.scenes["top-to-bottom"].path
    stored = parse_diagram_file(path).frontmatter
    first, *rest = [str(one) for one in stored["connection-ids-used"]]  # type: ignore[union-attr]

    edited = mcp.artifact_edit_diagram(
        artifact_id=path.stem, connection_ids=rest, dry_run=False, repo_root=str(rendered_model.repo),
    )
    assert edited["wrote"], edited
    body = parse_diagram_file(path).puml_body
    assert first not in str(parse_diagram_file(path).frontmatter["connection-ids-used"])

    svg, warnings = render_puml_svg(body, rendered_model.repo, DIAGRAM_TYPE)

    assert svg is not None and not is_error_picture(svg), warnings
