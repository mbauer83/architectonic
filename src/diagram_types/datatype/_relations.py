"""The PlantUML lines of a data-type diagram's relations: the binary ones, the n-ary ones and association classes.

A binary relation carries at each end a multiplicity, a role name, whether it is navigable and its qualifiers
(UML 2.5.1 §11.5); PlantUML draws the role and the multiplicity as one end label, navigability as an arrowhead and a
qualifier as a box at the end (`A [key : String] -- B`). An n-ary association is a diamond (`<> n`) joined to each
classifier by a `dt-association-end` carrying the same three. An association class is joined by a dashed line to
its association: `(A, B) .. C` for a binary one — PlantUML routes that association through the joining point — and
`n .. C` for a diamond.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from typing import Any

_ALIAS_RE = re.compile(r"[^A-Za-z0-9_]")
_NEWLINE_RE = re.compile(r"\r?\n|\r")
_QUALIFIER_CLOSE = re.compile(r"[\[\]]")

#: dt-* conn_type → the PlantUML arrow drawn for it, before any navigability.
PUML_ARROWS: dict[str, str] = {
    "dt-association": "--",
    "dt-aggregation": "o--",
    "dt-composition": "*--",
    "dt-generalization": "--|>",
    "dt-dependency": "..>",
    "dt-realization": "..|>",
}

#: The relations whose ends carry a role, navigability and qualifiers.
_ENDED = frozenset({"dt-association", "dt-aggregation", "dt-composition"})

ASSOCIATION_NODE = "association_node"
ASSOCIATION_END = "dt-association-end"


def safe_alias(raw_id: str) -> str:
    return "_" + _ALIAS_RE.sub("_", raw_id)


#: The kinds of record a data-type diagram draws as shapes of their own: a card, a package, an n-ary diamond.
_DRAWN_AS_SHAPES = ("classifier", "package", ASSOCIATION_NODE)


def drawn_shape_aliases(diagram_entities: object) -> dict[str, str]:
    """Each record the diagram draws as a shape, by its id, with the alias it is declared under (`safe_alias`)."""
    stated = diagram_entities if isinstance(diagram_entities, Mapping) else {}
    rows = [row for kind in _DRAWN_AS_SHAPES if isinstance(listed := stated.get(kind), list) for row in listed]
    return {
        str(record["id"]): safe_alias(str(record["id"]))
        for record in rows
        if isinstance(record, Mapping) and record.get("id")
    }


def safe_text(text: str) -> str:
    return _NEWLINE_RE.sub(" ", text)


def _end_label(role: object, multiplicity: object) -> str:
    """The text at one end: the role name, then the multiplicity, as UML places both there."""
    return " ".join(safe_text(str(part)).replace('"', "'") for part in (role, multiplicity) if part)


def _qualifiers(raw: object) -> str:
    """A qualifier box's text: each `{name, type}` as `name : type`, comma separated; empty where there are none."""
    items = [item for item in (raw if isinstance(raw, list) else []) if isinstance(item, Mapping)]
    texts = [
        f"{item.get('name')} : {item.get('type')}" if item.get("type") else str(item.get("name") or "")
        for item in items
    ]
    return _QUALIFIER_CLOSE.sub("", safe_text(", ".join(text for text in texts if text)))


def _arrow(conn_type: str, kc: Mapping[str, Any]) -> str:
    """The arrow with navigability: an arrowhead at a navigable end, never where a diamond already is."""
    arrow = PUML_ARROWS.get(conn_type, "--")
    if conn_type not in _ENDED:
        return arrow
    if kc.get("tgt_navigable"):
        arrow = f"{arrow}>"
    if kc.get("src_navigable") and conn_type == "dt-association":
        arrow = f"<{arrow}"
    return arrow


def render_connection(kc: Mapping[str, Any]) -> list[str]:
    src = safe_alias(str(kc.get("source") or ""))
    tgt = safe_alias(str(kc.get("target") or ""))
    conn_type = str(kc.get("conn_type") or "dt-association")
    src_end = _end_label(kc.get("src_role"), kc.get("src_multiplicity"))
    tgt_end = _end_label(kc.get("tgt_role"), kc.get("tgt_multiplicity"))
    src_qualifier = _qualifiers(kc.get("src_qualifiers"))
    tgt_qualifier = _qualifiers(kc.get("tgt_qualifiers"))
    label = safe_text(str(kc.get("label") or ""))

    left = "".join((src, f" [{src_qualifier}]" if src_qualifier else "", f' "{src_end}"' if src_end else ""))
    right = "".join((f'"{tgt_end}" ' if tgt_end else "", f"[{tgt_qualifier}] " if tgt_qualifier else "", tgt))
    lines = [f"{left} {_arrow(conn_type, kc)} {right}{f' : {label}' if label else ''}"]
    note = safe_text(str(kc.get("note") or "")).strip()
    if note:
        lines.extend(("note on link", note, "end note"))
    return lines


def render_association_nodes(nodes: Sequence[Mapping[str, Any]], connections: Sequence[Mapping[str, Any]]) -> list[str]:
    """Each n-ary association's diamond, then its ends — the multiplicity and role at the classifier's side."""
    lines = [f"<> {safe_alias(str(node.get('id') or ''))}" for node in nodes]
    for kc in connections:
        if kc.get("conn_type") != ASSOCIATION_END:
            continue
        end = _end_label(kc.get("role"), kc.get("multiplicity"))
        end_part = f'"{end}" ' if end else ""
        arrow = "-->" if kc.get("navigable") else "--"
        source, target = (safe_alias(str(kc.get(side) or "")) for side in ("source", "target"))
        lines.append(f"{source} {arrow} {end_part}{target}")
    return lines


def render_association_classes(
    classifiers: Sequence[Mapping[str, Any]], nodes: Sequence[Mapping[str, Any]],
    connections: Sequence[Mapping[str, Any]],
) -> list[str]:
    """The dashed line joining each association class to its association — a binary one, or a diamond."""
    node_ids = {str(node.get("id") or "") for node in nodes}
    binary = {
        str(kc.get("id") or ""): kc for kc in connections
        if kc.get("conn_type") in _ENDED and kc.get("id")
    }
    lines: list[str] = []
    for classifier in classifiers:
        of = str(classifier.get("association_class_of") or "")
        alias = safe_alias(str(classifier.get("id") or ""))
        if of in node_ids:
            lines.append(f"{safe_alias(of)} .. {alias}")
        elif of in binary:
            ends = binary[of]
            lines.append(f"({safe_alias(str(ends.get('source') or ''))}, "
                         f"{safe_alias(str(ends.get('target') or ''))}) .. {alias}")
    return lines
