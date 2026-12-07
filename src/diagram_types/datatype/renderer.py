"""Datatype diagram PUML renderer — restricted UML class diagram (no operations).

diagram_entities keys:
  classifier: [{id, label?, classifier_kind?, attributes?: [...], literals?: [...],
                is_abstract?: bool, identity?: [attr_id...],
                unique_keys?: [{name?, attribute_ids: [attr_id...]}]}]
  generalization_set: [{id, label?, is_covering?: bool, is_disjoint?: bool}]
  package: [{id, label?}] — a frame around its members (`_packages.py`)
  association_node: [{id}] — an n-ary association's diamond (`_relations.py`)

diagram_connections (all with conn_type from the dt-* vocabulary):
  dt-association   — solid line (symmetric)
  dt-aggregation   — hollow diamond at source (whole → part, shared)
  dt-composition   — filled diamond at source (whole → part, exclusive)
  dt-generalization — hollow triangle at target (child → parent)
  dt-dependency    — dashed arrow (source uses/depends-on target)
  dt-realization   — dashed line, hollow triangle at the interface
  dt-package-member — no line: the member is drawn inside its package
  dt-association-end — an n-ary association's diamond to one classifier

  Each connection dict: {source, target, conn_type, src_multiplicity?,
                         tgt_multiplicity?, label?, src_role?, tgt_role?,
                         src_navigable?, tgt_navigable?, src_qualifiers?,
                         tgt_qualifiers?} (`_relations.py`)
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from src.diagram_types.datatype._packages import packaged
from src.diagram_types.datatype._relations import (
    ASSOCIATION_NODE,
    PUML_ARROWS,
    render_association_classes,
    render_association_nodes,
    render_connection,
)
from src.diagram_types.datatype._relations import safe_alias as _safe_alias
from src.diagram_types.datatype._relations import safe_text as _safe_text
from src.domain.diagrams.rendering_options import RenderingChoices
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.ontology_protocol import DiagramRendererReferences
from src.infrastructure.rendering.puml_label_wrapping import label_wrap_skinparams

# classifier_kind → (puml keyword, stereotype label or None, spot letter and colour or None)
#
# The spot is the circled letter PlantUML draws on the box, and it is what a reader sees before any
# stereotype text. `class` and `enum` carry their own — a green **C** and a green **E** — so a kind
# rendered with the `class` keyword got the class spot whatever its stereotype said, and a primitive
# was labelled «primitive» while being badged as a class. A custom spot, `<<(P,#colour) primitive>>`,
# replaces the letter as well as the text.
#
# `enumeration` keeps PlantUML's own: the `enum` keyword already draws the right one.
_KIND_META: dict[str, tuple[str, str | None, str | None]] = {
    "class": ("class", None, None),
    "datatype": ("class", "datatype", "D,#B4A7E5"),
    "enumeration": ("enum", None, None),
    "primitive": ("class", "primitive", "P,#A9DCDF"),
    "interface": ("interface", None, None),
}


def _keyword(kind: str, is_abstract: bool) -> str:
    keyword, _, _ = _KIND_META.get(kind, ("class", None, None))
    return f"abstract {keyword}" if is_abstract and keyword == "class" else keyword


#: The spot PlantUML draws for each keyword this renderer writes, where a kind carries no spot of its own:
#: its letter and its fill, as the pinned PlantUML draws them (read from its picture of each keyword).
_KEYWORD_SPOTS: dict[str, tuple[str, str]] = {
    "class": ("C", "#ADD1B2"),
    "abstract class": ("A", "#A9DCDF"),
    "interface": ("I", "#B4A7E5"),
    "enum": ("E", "#EB937F"),
}


def classifier_spot(kind: str, is_abstract: bool) -> tuple[str, str]:
    """The letter and fill of the spot a classifier of *kind* is drawn with: its kind's own, else its keyword's."""
    _, label, spot = _KIND_META.get(kind, ("class", None, None))
    if spot and label:
        letter, fill = spot.split(",", 1)
        return letter, fill
    return _KEYWORD_SPOTS.get(_keyword(kind, is_abstract), _KEYWORD_SPOTS["class"])


def _stereotype_token(kind: str) -> str:
    """The `<<…>>` a kind is drawn with — its spot and its label, or neither."""
    _, label, spot = _KIND_META.get(kind, ("class", None, None))
    if spot and label:
        return f"<<({spot}) {label}>>"
    return f"<<{label}>>" if label else ""


def _key_markers(c: dict[str, Any]) -> dict[str, list[str]]:
    """Map attribute id → PUML key markers ({id}, {unique}, {unique:name})."""
    markers: dict[str, list[str]] = {}
    for attr_id in (c.get("identity") or []):
        markers.setdefault(str(attr_id), []).append("{id}")
    for key in (c.get("unique_keys") or []):
        if not isinstance(key, dict):
            continue
        name = str(key.get("name") or "").strip()
        marker = f"{{unique:{name}}}" if name else "{unique}"
        for attr_id in (key.get("attribute_ids") or []):
            markers.setdefault(str(attr_id), []).append(marker)
    return markers


def _render_attr(attr: dict[str, Any], markers: dict[str, list[str]]) -> str:
    name = str(attr.get("name") or "")
    parts: list[str] = [f"  + {name}"]
    atype = str(attr.get("type") or "")
    if atype:
        parts.append(f" : {atype}")
    mult = str(attr.get("multiplicity") or "")
    if mult:
        parts.append(f" [{mult}]")
    if attr.get("optional"):
        parts.append(" {optional}")
    parts.extend(f" {marker}" for marker in markers.get(str(attr.get("id") or ""), []))
    return "".join(parts)


def _key_note_lines(c: dict[str, Any], alias: str) -> list[str]:
    """A composite-key note resolving attribute ids → names for readability."""
    id_to_name = {
        str(a.get("id") or ""): str(a.get("name") or "")
        for a in (c.get("attributes") or [])
        if isinstance(a, dict)
    }
    def names(ids: Any) -> str:
        return ", ".join(id_to_name.get(str(i), str(i)) for i in ids)

    body: list[str] = []
    identity: list[Any] = c.get("identity") or []
    if len(identity) > 1:
        body.append(f"«identity» ({names(identity)})")
    for key in (c.get("unique_keys") or []):
        if isinstance(key, dict) and (key.get("attribute_ids") or []):
            label = str(key.get("name") or "").strip()
            head = f"«unique {label}»" if label else "«unique»"
            body.append(f"{head} ({names(key['attribute_ids'])})")
    return [f"note right of {alias}", *body, "end note"] if body else []


def _render_classifier(c: dict[str, Any]) -> list[str]:
    eid = str(c.get("id") or "")
    label = _safe_text(str(c.get("label") or eid))
    kind = str(c.get("classifier_kind") or "class")
    alias = _safe_alias(eid)
    stereotype = _stereotype_token(kind)

    # PlantUML class syntax requires the stereotype AFTER the alias:
    #   class "Label" as Alias <<(P,#colour) stereotype>> { … }
    head_parts = [_keyword(kind, bool(c.get("is_abstract"))), f'"{label}"', f"as {alias}"]
    if stereotype:
        head_parts.append(stereotype)
    lines: list[str] = [" ".join(head_parts) + " {"]

    if kind == "enumeration":
        lines.extend(f"  {_safe_text(str(lit))}" for lit in (c.get("literals") or []))
    else:
        markers = _key_markers(c)
        lines.extend(
            _render_attr(attr, markers)
            for attr in (c.get("attributes") or [])
            if isinstance(attr, dict)
        )

    lines.append("}")
    lines.extend(_key_note_lines(c, alias))
    note = _safe_text(str(c.get("note") or "")).strip()
    if note:
        lines.extend((f"note right of {alias}", note, "end note"))
    return lines


def _gen_set_constraint(gset: dict[str, Any]) -> str:
    covering = "complete" if gset.get("is_covering") else "incomplete"
    disjoint = "disjoint" if gset.get("is_disjoint") else "overlapping"
    return f"{{{covering}, {disjoint}}}"


def _render_generalization_sets(
    gen_sets: list[dict[str, Any]],
    connections: list[dict[str, Any]],
) -> list[str]:
    """Render a constraint note per generalization_set referenced by ≥1 dt-generalization.

    The note is attached to the general (target) classifier of the set's generalizations.
    """
    sets_by_id = {str(s.get("id") or ""): s for s in gen_sets if isinstance(s, dict)}
    general_end: dict[str, str] = {}
    for conn in connections:
        if str(conn.get("conn_type") or "") != "dt-generalization":
            continue
        set_id = str(conn.get("generalization_set") or "")
        if set_id and set_id in sets_by_id and set_id not in general_end:
            general_end[set_id] = str(conn.get("target") or "")

    lines: list[str] = []
    for set_id, target in general_end.items():
        if not target:
            continue
        gset = sets_by_id[set_id]
        label = _safe_text(str(gset.get("label") or set_id))
        note = _safe_text(str(gset.get("note") or "")).strip()
        lines.extend((
            f"note bottom of {_safe_alias(target)}",
            f"GeneralizationSet «{label}» {_gen_set_constraint(gset)}",
            *([note] if note else []),
            "end note",
        ))
    return lines


def _records(entities: Mapping[str, object], kind: str) -> list[dict[str, Any]]:
    raw = entities.get(kind)
    return [record for record in (raw if isinstance(raw, (list, tuple)) else []) if isinstance(record, dict)]


class DatatypePumlRenderer:
    def __init__(self, config: Mapping[str, Any]) -> None:
        self._config = dict(config)

    def render_body(
        self,
        name: str,
        entities: Sequence[EntityRecord],
        connections: Sequence[ConnectionRecord],
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
        rendering_options: RenderingChoices | None = None,
    ) -> str:
        del entities, connections, diagram_type, repo_root
        kd = diagram_entities or {}
        classifiers = _records(kd, "classifier")
        kcs: list[dict[str, Any]] = [
            kc for kc in (diagram_connections or []) if isinstance(kc, dict)
        ]
        gen_sets = _records(kd, "generalization_set")

        lines: list[str] = [
            f"@startuml {_safe_text(name)}",
            "skinparam linetype ortho",
            *label_wrap_skinparams(self._config),
            "",
        ]
        lines.extend(packaged(classifiers, _records(kd, "package"), kcs, _render_classifier))
        nodes = _records(kd, ASSOCIATION_NODE)
        for kc in kcs:
            if kc.get("conn_type") in PUML_ARROWS:
                lines.extend(render_connection(kc))
        lines.extend(render_association_nodes(nodes, kcs))
        lines.extend(render_association_classes(classifiers, nodes, kcs))
        lines.extend(_render_generalization_sets(gen_sets, kcs))
        lines += ["", "@enduml"]
        return "\n".join(lines)

    def inject_includes(self, body: str, repo_root: Path) -> str:
        del repo_root
        return body

    def collect_references(
        self,
        diagram_type: str,
        repo_root: Path,
        *,
        diagram_entities: Mapping[str, object] | None = None,
        diagram_connections: list[dict[str, object]] | None = None,
        bindings: list[dict[str, object]] | None = None,
    ) -> DiagramRendererReferences:
        del diagram_type, repo_root, diagram_entities, diagram_connections
        entity_ids: list[str] = []
        conn_ids: list[str] = []
        for b in bindings or []:
            if not isinstance(b, dict):
                continue
            target = b.get("target")
            if not isinstance(target, dict):
                continue
            eid = target.get("entity_id")
            cid = target.get("connection_id")
            if eid and str(eid) not in entity_ids:
                entity_ids.append(str(eid))
            if cid and str(cid) not in conn_ids:
                conn_ids.append(str(cid))
        return DiagramRendererReferences(
            entity_ids=tuple(entity_ids),
            connection_ids=tuple(conn_ids),
        )
