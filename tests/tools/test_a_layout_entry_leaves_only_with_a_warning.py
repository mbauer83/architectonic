"""A stored layout entry leaves a diagram only with a warning that names it, whichever write takes it.

A sync and a whole-set edit already said it — "Dropped from the layout, as the diagram no longer holds
them: element …" (`layout_for_write`). The canvas save and the arrange route cut the layout down to the
new membership before the write saw it (`diagram_layout_patch.matched_to`), so the write was handed a
layout with nothing left to report and the place a person had given an element went without a word. Both
now say it in the same sentence, from the one place it is worded (`EntriesNamingNothing.said_as_dropped`).
"""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import TypeAdapter

from src.domain.artifact_id import stable_id
from src.domain.diagrams.layout.layout_block import Layout
from src.domain.diagrams.layout.layout_checks import DiagramIdentities, EntriesNamingNothing
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_composition import DiagramReplacement
from src.infrastructure.diagram_layout_wire import ArrangeIntent
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram, artifact_replace_diagram
from src.infrastructure.rendering.layout.diagram_geometry import stored_geometry
from src.infrastructure.write.artifact_write.diagram_layout_patch import matched_to
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.rendered_pictures import RenderedModel, plantuml_available

INTENTS = TypeAdapter(list[ArrangeIntent])
SAID = "Dropped from the layout, as the diagram no longer holds them:"


def _keys(model: RenderedModel, path: Path) -> list[str]:
    geometry = stored_geometry(parse_diagram_file(path), path.stem, model.repo, process_runtime_catalogs().ontology)
    return [str(row["key"]) for row in geometry["elements"]]  # type: ignore[index, union-attr]


def test_the_sentence_names_each_kind_of_entry_and_is_none_for_nothing() -> None:
    assert EntriesNamingNothing().said_as_dropped() is None
    # A rule nothing satisfies keeps its entry, so it is not said to have gone.
    assert EntriesNamingNothing(rules=("rule:domain=x",)).said_as_dropped() is None
    said = EntriesNamingNothing(elements=("APP@1.a",), boxes=("g-1",), relations=("r",)).said_as_dropped()
    assert said == f"{SAID} element APP@1.a; box g-1; relation r."


def test_cutting_a_layout_down_to_what_a_diagram_holds_says_what_went() -> None:
    from src.domain.diagrams.layout.layout_block import read_layout

    layout: Layout = read_layout({"elements": {"APP@1.kept": {"x": 0, "y": 0}, "APP@2.gone": {"x": 9, "y": 9}}})
    holds = DiagramIdentities(
        instances=frozenset({"APP@1.kept"}), grouping_ids=frozenset(), relations={},
        rule_admits=lambda _key: False,
    )
    warnings: list[str] = []

    kept = matched_to(layout, holds, None, warnings)

    assert set(kept.elements) == {"APP@1.kept"}
    assert warnings == [f"{SAID} element APP@2.gone."]


@pytest.mark.skipif(not plantuml_available(), reason="plantuml.jar not found")
def test_a_canvas_save_that_takes_a_placed_element_off_says_its_place_went(rendered_model: RenderedModel) -> None:
    model = rendered_model
    path = Path(model.scenes["top-to-bottom"].path)
    stored = parse_frontmatter(path.read_text(encoding="utf-8"))
    members = [str(one) for one in stored["entity-ids-used"]]
    # Laid out, with a place stated for every element — the one that leaves included.
    artifact_arrange_diagram(
        artifact_id=path.stem, dry_run=False, repo_root=str(model.repo),
        intents=INTENTS.validate_python([{"intent": "align", "keys": _keys(model, path)[:2], "edge": "left"}]),
    )
    placed = parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["elements"]
    leaving = next(one for one in members if stable_id(one) in placed)
    staying = [one for one in members if one != leaving]
    relations = [str(one) for one in stored["connection-ids-used"] if stable_id(leaving) not in str(one)]

    answer = artifact_replace_diagram(
        artifact_id=path.stem, repo_root=str(model.repo),
        replacement=DiagramReplacement.model_validate({
            "diagram_type": stored["diagram-type"], "name": stored["name"], "entity_ids": staying,
            "connection_ids": relations, "layout_patch": {}, "dry_run": False,
        }),
    )

    assert answer["wrote"] is True, answer
    said = [one for one in answer.get("warnings", []) if str(one).startswith(SAID)]  # type: ignore[union-attr]
    assert said and stable_id(leaving) in said[0], answer.get("warnings")
    assert stable_id(leaving) not in parse_frontmatter(path.read_text(encoding="utf-8"))["layout"]["elements"]
