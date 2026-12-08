"""The canvas offers what the server would accept: both evaluators are held to one fixture (plan §3.3).

`tests/fixtures/structure_offers.json` states, for every diagram type that declares an arrangement, the structure
the catalogue serves for it and a few scenes of its content with the answers to two questions: may each kind be
created yet (`palette_offer`), and which connections drawn between two of its nodes the facets about ends refuse
(`introduced_refusals`). This test holds the fixture to the domain;
`tools/gui/src/domain/__tests__/structureOffers.test.ts` and `connectOffers.test.ts` hold the canvas's TypeScript
evaluators to the same fixture. A declaration that changes makes this fail
with the command that writes the fixture again:

    STRUCTURE_OFFERS_WRITE=1 uv run pytest tests/diagram_types/test_structure_offers_fixture.py
"""

from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any

import pytest

from src.domain.diagrams.structure.commands import CreatePart, RemovePart
from src.domain.diagrams.structure.content import DiagramContent, Link, diagram_content
from src.domain.diagrams.structure.declaration import Free, StructureDeclaration
from src.domain.diagrams.structure.evaluation import introduced_refusals
from src.domain.diagrams.structure.facets import Acyclic, ExclusiveTarget, KindCompatibility, PermittedEnd
from src.domain.diagrams.structure.offers import Disabled, palette_offer
from src.domain.diagrams.structure.part_commands import StructureRefusal, apply_command
from src.infrastructure.app_bootstrap import build_module_registry
from src.infrastructure.rest.contracts.diagram_structure import structure_payload

_FIXTURE = Path(__file__).resolve().parents[1] / "fixtures" / "structure_offers.json"

#: Content each type is asked about: nothing yet, then what the first prerequisites make possible.
_SCENES: dict[str, list[dict[str, Any]]] = {
    "activity": [
        {"name": "empty", "entities": {}, "connections": []},
        {"name": "two lanes", "entities": {"swimlane": [{"id": "you"}, {"id": "sys"}]}, "connections": []},
        {
            "name": "a lane with an action",
            "entities": {"swimlane": [{"id": "you"}, {"id": "sys"}], "action": [{"id": "a", "label": "Act"}]},
            "connections": [{"id": "al", "conn_type": "step-in-lane", "source": "a", "target": "you"}],
        },
    ],
    "sequence": [
        {"name": "empty", "entities": {}, "connections": []},
        {"name": "one lifeline", "entities": {"lifeline": [{"id": "l1", "label": "A"}]}, "connections": []},
    ],
    "datatype": [
        {"name": "empty", "entities": {}, "connections": []},
        {
            "name": "a package and a class",
            "entities": {
                "package": [{"id": "p", "label": "Model"}],
                "classifier": [{"id": "c", "label": "Artifact", "classifier_kind": "class"}],
            },
            "connections": [],
        },
        {
            "name": "classifiers of every kind, a generalization and a composition",
            "entities": {
                "package": [{"id": "p", "label": "Model"}],
                "classifier": [
                    {"id": "art", "label": "Artifact", "classifier_kind": "class"},
                    {"id": "dia", "label": "Diagram", "classifier_kind": "class"},
                    {"id": "fm", "label": "Frontmatter", "classifier_kind": "datatype"},
                    {"id": "nm", "label": "Named", "classifier_kind": "interface"},
                    {"id": "st", "label": "Status", "classifier_kind": "enumeration"},
                    {"id": "aid", "label": "ArtifactId", "classifier_kind": "primitive"},
                    {"id": "un", "label": "Unkinded"},
                ],
            },
            "connections": [
                {"id": "g", "conn_type": "dt-generalization", "source": "dia", "target": "art"},
                {"id": "c", "conn_type": "dt-composition", "source": "dia", "target": "fm"},
            ],
        },
    ],
}

#: The facets about a connection's ends, and the rules they report under: what the canvas's chooser answers
#: before the step is taken.
_CONNECT_FACETS = (PermittedEnd, KindCompatibility, Acyclic, ExclusiveTarget)
_CONNECT_RULES = frozenset({"permitted-end", "kind-compatibility", "acyclic", "exclusive-target"})
_PROJECTED = frozenset({"c4-system-context", "c4-container", "c4-component", "c4-deployment", "c4-system-landscape"})


def _structure(diagram_type: str) -> StructureDeclaration:
    module = build_module_registry(complete_vocabulary=True).find_diagram_type(diagram_type)
    assert module is not None, diagram_type
    return module.structure


def _palette(content: DiagramContent, declaration: StructureDeclaration) -> dict[str, Any]:
    def answer(kind: str) -> dict[str, Any]:
        offered = palette_offer(content, declaration, kind)
        need = offered.prerequisite if isinstance(offered, Disabled) else None
        return {"offered": not isinstance(offered, Disabled), "prerequisite": need.kind if need else None}

    return {kind: answer(kind) for kind in sorted(declaration.kinds)}


def _connect(content: DiagramContent, declaration: StructureDeclaration) -> dict[str, list[str]]:
    """For each connection a facet about ends names, the `source>target` pairs drawing it would be refused."""
    connections = sorted({
        facet.connection for facet in declaration.facets if isinstance(facet, _CONNECT_FACETS)
    })

    def refused(connection: str, source: str, target: str) -> bool:
        drawn = content.with_links([*content.links, Link("drawn", connection, source, target)])
        return any(finding.rule in _CONNECT_RULES for finding in introduced_refusals(content, drawn, declaration))

    ids = [node.id for node in content.nodes]
    return {
        connection: [f"{source}>{target}" for source in ids for target in ids if refused(connection, source, target)]
        for connection in connections
    }


def _answers() -> dict[str, Any]:
    stated: dict[str, Any] = {}
    for diagram_type, scenes in _SCENES.items():
        declaration = _structure(diagram_type)
        stated[diagram_type] = {
            "structure": structure_payload(diagram_type, declaration),
            "scenes": [
                {
                    **scene,
                    "palette": _palette(content := diagram_content(scene["entities"], scene["connections"]),
                                        declaration),
                    "connect": _connect(content, declaration),
                }
                for scene in scenes
            ],
        }
    return {"types": stated}


def test_the_fixture_states_what_the_domain_answers() -> None:
    answers = json.loads(json.dumps(_answers()))
    if os.environ.get("STRUCTURE_OFFERS_WRITE"):
        _FIXTURE.write_text(json.dumps(answers, indent=1, sort_keys=True) + "\n", encoding="utf-8")

    assert json.loads(_FIXTURE.read_text(encoding="utf-8")) == answers


@pytest.mark.parametrize("diagram_type", sorted(_SCENES))
def test_every_type_that_declares_an_arrangement_is_asked_about(diagram_type: str) -> None:
    """A scene set per arranged type; a type that gains an arrangement without one fails the next test."""
    assert _structure(diagram_type).arrangement is not None


def test_no_arranged_type_goes_unasked() -> None:
    arranged = {
        str(name) for name, module in build_module_registry(complete_vocabulary=True).all_diagram_types().items()
        if module.structure.arrangement is not None
    }

    assert arranged == set(_SCENES) | _PROJECTED


@pytest.mark.parametrize("diagram_type", sorted(_PROJECTED))
def test_projected_content_is_arranged_freely_and_refuses_part_commands(diagram_type: str) -> None:
    module = build_module_registry(complete_vocabulary=True).find_diagram_type(diagram_type)
    assert module is not None and module.arranges_on_canvas
    assert isinstance(module.structure.arrangement, Free)
    assert not module.edits_content_on_canvas
    kind = sorted(module.structure.kinds)[0]
    content = diagram_content({kind: [{"id": "existing"}]}, [])
    for command in (CreatePart("new", kind), RemovePart("existing")):
        result = apply_command(content, module.structure, command)
        assert isinstance(result, StructureRefusal)
        assert "projection determines" in result.reason
