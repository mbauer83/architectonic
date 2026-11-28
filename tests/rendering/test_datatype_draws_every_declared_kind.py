"""Every kind and end field the data-type ontology declares is drawn (owner: close the notation gaps in 0.13.0).

The declaration once held interfaces, realizations, packages, n-ary associations, association classes, and the
role, navigability and qualifiers of a relation's ends back as `undrawn`, because the renderer had no line for
them. These tests state the PlantUML each becomes, that PlantUML draws it, and that the declaration holds nothing
back — so a kind added to the ontology without a renderer line fails here rather than reaching a canvas.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from src.diagram_types.datatype import module as datatype
from src.diagram_types.datatype.renderer import DatatypePumlRenderer


def _render(entities: dict[str, Any], connections: list[dict[str, object]] | None = None) -> str:
    return DatatypePumlRenderer({}).render_body(
        "Model", [], [], "datatype", Path("/tmp"), diagram_entities=entities, diagram_connections=connections or [],
    )


def _classes(*ids: str, kind: str = "class") -> list[dict[str, object]]:
    return [{"id": one, "label": one.upper(), "classifier_kind": kind} for one in ids]


def test_an_interface_is_declared_with_its_own_keyword_and_holds_attributes() -> None:
    iface = {"id": "i", "label": "Named", "classifier_kind": "interface",
             "attributes": [{"id": "a1", "name": "name", "type": "String"}]}
    puml = _render({"classifier": [iface]})
    assert 'interface "Named" as _i {' in puml
    assert "+ name : String" in puml


def test_a_realization_is_a_dashed_line_with_a_hollow_triangle() -> None:
    entities = {"classifier": [*_classes("c"), *_classes("i", kind="interface")]}
    puml = _render(entities, [{"id": "r", "conn_type": "dt-realization", "source": "c", "target": "i"}])
    assert "_c ..|> _i" in puml


def test_a_package_frames_its_members_and_nested_packages() -> None:
    entities = {"classifier": _classes("a", "b"), "package": [{"id": "p", "label": "Outer"},
                                                               {"id": "q", "label": "Inner"}]}
    links = [{"id": "m1", "conn_type": "dt-package-member", "source": "a", "target": "q"},
             {"id": "m2", "conn_type": "dt-package-member", "source": "q", "target": "p"}]
    puml = _render(entities, links)
    outer, inner = puml.index('package "Outer" as _p {'), puml.index('package "Inner" as _q {')
    assert outer < inner < puml.index('class "A" as _a')
    assert puml.index('class "B" as _b') < outer, "what no package holds is declared at the top"


def test_a_package_cycle_is_drawn_once_with_its_members() -> None:
    entities = {"classifier": _classes("a"), "package": [{"id": "p", "label": "P"}, {"id": "q", "label": "Q"}]}
    links = [{"id": "m1", "conn_type": "dt-package-member", "source": "p", "target": "q"},
             {"id": "m2", "conn_type": "dt-package-member", "source": "q", "target": "p"},
             {"id": "m3", "conn_type": "dt-package-member", "source": "a", "target": "p"}]
    puml = _render(entities, links)
    # Q holds nothing it has not already drawn, so it is drawn as a folder: still once.
    assert puml.count('as _p {') == 1 and puml.count('as _q <<Folder>> {') == 1
    assert puml.count('class "A" as _a') == 1


def test_an_end_shows_its_role_with_its_multiplicity_and_a_navigable_end_an_arrowhead() -> None:
    link = {"id": "l", "conn_type": "dt-association", "source": "a", "target": "b", "src_role": "owner",
            "src_multiplicity": "1", "tgt_role": "items", "tgt_multiplicity": "0..*", "tgt_navigable": True}
    puml = _render({"classifier": _classes("a", "b")}, [link])
    assert '_a "owner 1" --> "items 0..*" _b' in puml


def test_both_ends_navigable_draw_two_arrowheads_but_never_over_a_diamond() -> None:
    both = {"id": "l", "conn_type": "dt-association", "source": "a", "target": "b", "src_navigable": True,
            "tgt_navigable": True}
    whole = {"id": "w", "conn_type": "dt-composition", "source": "a", "target": "b", "src_navigable": True,
             "tgt_navigable": True}
    puml = _render({"classifier": _classes("a", "b")}, [both, whole])
    assert "_a <--> _b" in puml
    assert "_a *--> _b" in puml


def test_a_qualifier_is_a_box_at_its_end() -> None:
    link = {"id": "l", "conn_type": "dt-association", "source": "a", "target": "b",
            "src_qualifiers": [{"name": "key", "type": "String"}], "tgt_multiplicity": "0..1"}
    puml = _render({"classifier": _classes("a", "b")}, [link])
    assert '_a [key : String] -- "0..1" _b' in puml


def test_an_nary_association_is_a_diamond_with_an_end_to_each_classifier() -> None:
    entities = {"classifier": _classes("a", "b", "c"), "association_node": [{"id": "n"}]}
    ends = [{"id": f"e{one}", "conn_type": "dt-association-end", "source": "n", "target": one,
             "multiplicity": "1..*" if one == "a" else "", "role": "x" if one == "c" else ""} for one in "abc"]
    puml = _render(entities, ends)
    assert "<> _n" in puml
    assert '_n -- "1..*" _a' in puml and "_n -- _b" in puml and '_n -- "x" _c' in puml


@pytest.mark.parametrize("of", ["l", "n"])
def test_an_association_class_joins_a_binary_association_or_a_diamond(of: str) -> None:
    entities = {"classifier": [*_classes("a", "b"), {"id": "k", "label": "K", "classifier_kind": "class",
                                                     "association_class_of": of}],
                "association_node": [{"id": "n"}]}
    links = [{"id": "l", "conn_type": "dt-association", "source": "a", "target": "b"}]
    puml = _render(entities, links)
    assert ("(_a, _b) .. _k" if of == "l" else "_n .. _k") in puml


def test_the_declaration_holds_nothing_back() -> None:
    assert not [facet for facet in datatype.structure.facets if type(facet).__name__ == "Undrawn"]


@pytest.mark.skipif(shutil.which("java") is None, reason="PlantUML needs a Java runtime")
def test_plantuml_draws_every_construct_without_an_error(tmp_path: Path) -> None:
    from src.infrastructure.rendering.puml_runtime import render_puml_svg  # noqa: PLC0415

    entities = {"classifier": [*_classes("a", "b", "c"), *_classes("i", kind="interface"),
                               {"id": "k", "label": "K", "classifier_kind": "class", "association_class_of": "l"},
                               {"id": "m", "label": "M", "classifier_kind": "class", "association_class_of": "n"}],
                "package": [{"id": "p", "label": "P"}], "association_node": [{"id": "n"}]}
    links = [{"id": "l", "conn_type": "dt-association", "source": "a", "target": "b", "src_role": "r",
              "tgt_navigable": True, "src_qualifiers": [{"name": "q", "type": "Int"}]},
             {"id": "r", "conn_type": "dt-realization", "source": "a", "target": "i"},
             {"id": "pm", "conn_type": "dt-package-member", "source": "i", "target": "p"},
             *({"id": f"e{one}", "conn_type": "dt-association-end", "source": "n", "target": one,
                "multiplicity": "*"} for one in "abc")]
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
    svg, warnings = render_puml_svg(_render(entities, links), tmp_path, "datatype")
    assert svg and "Syntax Error" not in svg, warnings
    assert 'data-qualified-name="_p"' in svg and 'data-qualified-name="_p._i"' in svg
