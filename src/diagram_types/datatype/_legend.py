"""What a data-type diagram's legend explains: the classifier spots it draws, and the relation lines.

A classifier's kind is what its spot says — the circled letter PlantUML draws on the box — so each kind
drawn gets its spot against the kind's declared name (`classifier_kind`). A relation is drawn in the
notation its connection type declares (`notation:` in `ontology.yaml`), so each type drawn as a line gets
that line against its declared name. Only the kinds this diagram draws, read from its own statements:
the renderer draws exactly those.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.diagram_types.datatype._classifier_kinds import classifier_kind_of
from src.diagram_types.datatype._relations import ASSOCIATION_NODE, PUML_ARROWS
from src.diagram_types.datatype.renderer import classifier_spot
from src.domain.diagrams.legend import DiagramLegend, DrawnDiagram, LegendCell, LegendRow
from src.domain.ontology_representation.relation_notation import parse_relation_notation
from src.infrastructure.rendering.legend_marks import heading, kind_label, relation_rows

#: The kinds in the order the ontology declares them, so a legend reads the same way on every diagram.
_KIND_ORDER = ("class", "datatype", "enumeration", "primitive", "interface")

#: The connection types' own prefix, which a reader of a data-type diagram does not need to be told.
_PREFIX = "dt-"

#: An n-ary association is drawn as a diamond joined to each classifier it relates.
_NARY_MARK = "◇"


def _records(entities: Mapping[str, object], key: str) -> list[Mapping[str, object]]:
    raw = entities.get(key)
    return [item for item in raw if isinstance(item, Mapping)] if isinstance(raw, list) else []


def _classifier_rows(entities: Mapping[str, object]) -> tuple[LegendRow, ...]:
    drawn = {
        (classifier_kind_of(record), bool(record.get("is_abstract")))
        for record in _records(entities, "classifier")
    }
    ordered = sorted(drawn, key=lambda kind: (_KIND_ORDER.index(kind[0]) if kind[0] in _KIND_ORDER else 99, kind))
    rows = tuple(
        LegendRow((
            LegendCell(text=classifier_spot(kind, is_abstract)[0], fill=classifier_spot(kind, is_abstract)[1]),
            LegendCell(text=kind_label(f"abstract {kind}" if is_abstract else kind)),
        ))
        for kind, is_abstract in ordered
    )
    return (heading("spot", "classifier kind"), *rows) if rows else ()


def _relation_rows(drawn: DrawnDiagram) -> tuple[LegendRow, ...]:
    types = {str(connection.get("conn_type") or "") for connection in drawn.diagram_connections}
    lines = {
        kind_label(conn_type.removeprefix(_PREFIX)): parse_relation_notation(dict(drawn.relation_notations[conn_type]))
        for conn_type in PUML_ARROWS
        if conn_type in types and conn_type in drawn.relation_notations
    }
    nary = (
        (LegendRow((LegendCell(text=_NARY_MARK), LegendCell(text=kind_label(ASSOCIATION_NODE)))),)
        if _records(drawn.diagram_entities, ASSOCIATION_NODE) else ()
    )
    rows = relation_rows(lines)
    return (*rows, *nary) if rows else ((heading("line", "relationship"), *nary) if nary else ())


def datatype_legend(drawn: DrawnDiagram) -> DiagramLegend:
    """The spots and lines *drawn* draws, each against the name its declaration gives it."""
    return DiagramLegend(rows=(*_classifier_rows(drawn.diagram_entities), *_relation_rows(drawn)))
