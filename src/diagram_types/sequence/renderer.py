"""Sequence diagram PUML renderer — PlantUML sequence syntax (v2 schema).

diagram_entities keys:
  lifeline:  [{id, label?, participant_type?}]           # array order = left-to-right
  message:   [{id, label?, arrow?, activate_target?, deactivate_source?}]  # array order = sequence
  grouping:  [{id, kind, label?, operands: [{guard?, start_message_id, end_message_id}]}]
  note:      [{id, text, placement?, lifeline_ids: [...], after_message_id?}]
  interaction_use: [{id, label, refers_to?, lifeline_ids: [...], after_message_id?}]
  participant_box: [{id, label?, first_lifeline_id, last_lifeline_id}]
  divider / delay: [{id, label?, after_message_id?}]

Messages are drawn by ``_messages``, what sits between them by ``_annotations``.

Connections in diagram_entities._connections (or diagram_connections parameter):
  seq-from:  message → lifeline  (source)
  seq-to:    message → lifeline  (target)
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from src.diagram_types.sequence._annotations import ANCHORED_KINDS, Annotations
from src.diagram_types.sequence._lifelines import bound_names, build_alias_map, participant_lines
from src.diagram_types.sequence._messages import MessageEnds, message_line
from src.domain.diagrams.rendering_options import RenderingChoices
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.ontology_representation.ontology_protocol import DiagramRendererReferences
from src.infrastructure.rendering.puml_label_wrapping import label_wrap_skinparams
from src.infrastructure.rendering.puml_text_escaping import puml_line_text

#: The operators PlantUML has a keyword for; every other declared operator (UML §17.6.2: seq, strict, neg,
#: assert, ignore, consider) is drawn as a ``group`` whose tab names the operator and whose guard follows it.
_KEYWORD_OPERATORS = frozenset({"alt", "opt", "loop", "par", "break", "critical", "group"})
#: The operators whose label, stated without a guard, is drawn where the guard goes.
_LABEL_IS_THE_GUARD = frozenset({"loop", "break", "critical"})


class SequencePumlRenderer:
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
        del diagram_type, entities, connections
        diagram_name = re.sub(r"[^a-zA-Z0-9_-]", "-", name.lower()).strip("-") or "sequence"
        kd = diagram_entities or {}

        # Prefer explicit diagram_connections; fall back to _connections in diagram_entities
        kcs: list[dict[str, object]] = diagram_connections or []
        if not kcs:
            raw = kd.get("_connections")
            if isinstance(raw, list):
                kcs = [c for c in raw if isinstance(c, dict)]

        lifelines = _read_list(kd, "lifeline")
        messages = _read_list(kd, "message")  # array order = sequence
        groupings = _read_list(kd, "grouping")

        alias_map = build_alias_map(lifelines, repo_root)
        ends = MessageEnds(_build_single(kcs, "seq-from"), _build_single(kcs, "seq-to"), alias_map)
        msg_id_to_idx = {str(m["id"]): i for i, m in enumerate(messages)}
        annotations = Annotations(
            {kind: _read_list(kd, kind) for kind in ANCHORED_KINDS}, frozenset(msg_id_to_idx), alias_map,
        )

        lines: list[str] = [
            f"@startuml {diagram_name}",
            *label_wrap_skinparams(self._config),
            f"title {puml_line_text(name)}",
            "",
            *participant_lines(
                lifelines, _read_list(kd, "participant_box"), alias_map, bound_names(lifelines, repo_root)),
        ]

        if lifelines:
            lines.append("")

        _emit_messages_with_groupings(messages, groupings, ends, annotations, msg_id_to_idx, lines)

        lines.append("")
        lines.append("@enduml")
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
        for b in (bindings or []):
            if not isinstance(b, dict):
                continue
            target = b.get("target")
            if not isinstance(target, dict):
                continue
            eid = target.get("entity_id")
            if eid and str(eid) not in entity_ids:
                entity_ids.append(str(eid))
            cid = target.get("connection_id")
            if cid and str(cid) not in conn_ids:
                conn_ids.append(str(cid))
            for cid2 in (target.get("connection_ids") or []):
                if cid2 and str(cid2) not in conn_ids:
                    conn_ids.append(str(cid2))
        return DiagramRendererReferences(entity_ids=tuple(entity_ids), connection_ids=tuple(conn_ids))


# ── Helpers ───────────────────────────────────────────────────────────────────


def _read_list(kd: Mapping[str, object], key: str) -> list[dict[str, Any]]:
    raw = kd.get(key)
    if not isinstance(raw, list):
        return []
    return [item for item in raw if isinstance(item, dict) and item.get("id")]


def _build_single(kcs: list[dict[str, object]], conn_type: str) -> dict[str, str]:
    return {
        str(kc["source"]): str(kc["target"])
        for kc in kcs
        if isinstance(kc, dict)
        and kc.get("conn_type") == conn_type
        and kc.get("source") and kc.get("target")
    }


def _read_operands(g: dict[str, Any]) -> list[dict[str, Any]]:
    ops = g.get("operands")
    if not isinstance(ops, list):
        return []
    return [op for op in ops if isinstance(op, dict)]


def _emit_messages_with_groupings(
    messages: list[dict[str, Any]],
    groupings: list[dict[str, Any]],
    ends: MessageEnds,
    annotations: Annotations,
    msg_id_to_idx: dict[str, int],
    lines: list[str],
) -> None:
    # open_at[idx] = [(grouping, span)], close_at[idx] = [(grouping, span)]
    # else_at[idx] = [(grouping, op_idx, guard, span)]
    open_at: dict[int, list[tuple[dict[str, Any], int]]] = {}
    close_at: dict[int, list[tuple[dict[str, Any], int]]] = {}
    else_at: dict[int, list[tuple[dict[str, Any], int, str, int]]] = {}

    for g in groupings:
        ops = _read_operands(g)
        if not ops:
            continue
        s_idx = msg_id_to_idx.get(str(ops[0].get("start_message_id") or ""))
        e_idx = msg_id_to_idx.get(str(ops[-1].get("end_message_id") or ""))
        if s_idx is None or e_idx is None:
            continue
        span = e_idx - s_idx
        open_at.setdefault(s_idx, []).append((g, span))
        close_at.setdefault(e_idx, []).append((g, span))
        for i, op in enumerate(ops[1:], 1):
            op_s = msg_id_to_idx.get(str(op.get("start_message_id") or ""))
            if op_s is not None:
                guard = str(op.get("guard") or "")
                else_at.setdefault(op_s, []).append((g, i, guard, span))

    for idx, msg in enumerate(messages):
        msg_id = str(msg.get("id") or "")

        # Else boundaries: innermost first (smallest span)
        for _g, _i, guard, _span in sorted(else_at.get(idx, []), key=lambda x: x[3]):
            lines.append(f"else {puml_line_text(guard)}" if guard else "else")

        # Open groupings: outermost first (largest span)
        for g, _span in sorted(open_at.get(idx, []), key=lambda x: -x[1]):
            lines.append(_grouping_open(g))

        line = message_line(msg, ends)
        if line is not None:
            lines.append(line)
        lines.extend(annotations.after(msg_id))

        # Close groupings: innermost first (smallest span)
        for _g, _span in sorted(close_at.get(idx, []), key=lambda x: x[1]):
            lines.append("end")

    lines.extend(annotations.at_end())


def _grouping_open(g: dict[str, Any]) -> str:
    """Open one grouping. **A guard is emitted bare**, never in brackets — except as a ``group``'s second label.

    PlantUML draws the brackets itself, and a single `[...]` in its source is *link* syntax —
    `[target label]` — so `alt [features computed]` rendered as a hyperlink whose target was the
    first token and whose label was the rest: the word "features" disappeared from the image.
    Measured against the bundled plantuml.jar, `alt [features computed]` draws `computed` and
    `alt features computed` draws `[features computed]`.

    Single-word guards round-trip either way, which is why this survived: they are the common case.

    A fragment's own ``label`` has no place on a keyword operator, whose one text is its guard: ``opt`` and
    ``alt`` dropped it, and ``loop`` drew it and dropped the guard. Stated, it goes on the tab beside the
    operator — ``group opt Only on weekdays [queue is open]`` — which closes and takes ``else`` as the keyword
    does. A ``loop``, ``break`` or ``critical`` stating a label and no guard keeps the label as its guard.

    An operator PlantUML has no keyword for is a ``group`` whose first label is the operator — the fragment's tab
    reads ``strict``, ``neg``, … as UML draws it — and whose guard is ``group``'s own bracketed second label, which
    PlantUML draws beside the tab.
    """
    kind = str(g.get("kind") or "opt")
    label = puml_line_text(str(g.get("label") or ""))
    ops = _read_operands(g)
    first_guard = puml_line_text(str(ops[0].get("guard") or "")) if ops else ""

    if kind not in _KEYWORD_OPERATORS:
        guard = first_guard or label
        return f"group {kind} [{guard}]" if guard else f"group {kind}"
    if not label:
        return f"{kind} {first_guard}" if first_guard else kind
    if kind in _LABEL_IS_THE_GUARD and not first_guard:
        return f"{kind} {label}"
    named = label if kind == "group" else f"{kind} {label}"
    return f"group {named} [{first_guard}]" if first_guard else f"group {named}"
