"""Helpers for extracting diagram-only EntityRecords and ConnectionRecords from frontmatter.

Supports both canonical 'id'-keyed formats (activity, C4) and 'node_id'-keyed formats (GSN).
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator, Mapping
from dataclasses import dataclass

from src.domain.artifact_id import held_record_id
from src.domain.diagrams.drawn_relations import held_connection_id
from src.domain.ontology_representation.artifact_types import ConnectionRecord, DiagramRecord, EntityRecord
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule


@dataclass(frozen=True)
class HeldRecordScope:
    """What a diagram type says about the records its diagrams hold.

    ``keys`` are the `diagram-entities` keys whose items are records (`held_record_keys`); everything
    else there is a statement about the diagram's instances and is never extracted as a record — an
    ArchiMate `occurrence` was indexed as an entity of type "occurrence" until this existed (B111).
    ``workspace_types`` are the held types whose ids are workspace-wide rather than diagram-local.
    ``named_by`` pairs a held type with the field whose words name its records, where the type draws
    other words on them than a label — an activity decision showed as "d1" in every list beside a
    picture that calls it "Known?". ``relation_type`` is the type of a held relation whose row states
    none (`held_relation_type`): a standalone C4 view's relations, which were never extracted without it.
    """

    keys: frozenset[str] = frozenset()
    workspace_types: frozenset[str] = frozenset()
    named_by: tuple[tuple[str, str], ...] = ()
    relation_type: str = ""


#: A diagram whose type is unknown holds no records.
NOTHING_HELD = HeldRecordScope()


def held_record_scopes(diagram_types: Iterable[tuple[str, DiagramTypeModule]]) -> dict[str, HeldRecordScope]:
    """Each diagram type's held-record scope, by type name — the one reading of what types declare."""
    return {
        str(name): HeldRecordScope(
            keys=module.held_record_keys,
            workspace_types=frozenset(
                owned.entity_type for owned in module.ui_config.diagram_only_types
                if owned.identity_scope == "workspace"
            ),
            named_by=tuple(
                (owned.entity_type, owned.named_by) for owned in module.ui_config.diagram_only_types if owned.named_by
            ),
            relation_type=module.held_relation_type,
        )
        for name, module in diagram_types
    }

_ID_KEYS: frozenset[str] = frozenset({"id", "node_id", "source_id", "target_id"})


def _diagram_local_id(item: dict[str, object]) -> str:
    """Return the canonical local ID for a diagram-entity item, checking 'id' then 'node_id'."""
    return str(item.get("id") or item.get("node_id") or "")


def _is_connection_item(item: dict[str, object]) -> bool:
    """True if this item looks like a connection (has source/target) but not an entity (no id/node_id)."""
    return bool(
        not _diagram_local_id(item)
        and (item.get("source") or item.get("source_id"))
        and (item.get("target") or item.get("target_id"))
        and item.get("conn_type")
    )


def _leaf_strings(value: object) -> Iterator[str]:
    """Yield every non-empty leaf string in *value*, descending lists/dicts, skipping ID keys."""
    if isinstance(value, str):
        if value:
            yield value
    elif isinstance(value, list):
        for v in value:
            yield from _leaf_strings(v)
    elif isinstance(value, dict):
        for k, v in value.items():
            if k not in _ID_KEYS:
                yield from _leaf_strings(v)


def _diagram_entity_content_text(item: dict[str, object]) -> str:
    """Collect leaf string values for FTS (skip ID-role fields)."""
    return " ".join(_leaf_strings({k: v for k, v in item.items() if k not in _ID_KEYS}))


def axis_entity_ids(extra: Mapping[str, object]) -> list[str]:
    """The entities a diagram lays out on its axes (``from-entity-ids`` / ``to-entity-ids``), in order.

    A matrix draws these as its rows and columns. It has no PlantUML body to declare aliases in, so a
    reader that finds a diagram's members by the aliases its body declares found none for a matrix.
    """
    ids: list[str] = []
    for axis_key in ("from-entity-ids", "to-entity-ids"):
        axis = extra.get(axis_key)
        if isinstance(axis, list):
            ids.extend(v for v in axis if isinstance(v, str) and v)
    return ids


def diagram_bound_entity_ids(extra: Mapping[str, object]) -> list[str]:
    """Workspace entity ids a diagram binds or links to via its frontmatter.

    Covers the matrix axes (``from-entity-ids``/``to-entity-ids``) and C4 ``bindings``
    (``target.entity_id``). Diagram-local nodes are not included here — their names are
    resolved separately via ``host_diagram_id``.
    """
    ids = axis_entity_ids(extra)
    bindings = extra.get("bindings")
    if isinstance(bindings, list):
        for binding in bindings:
            target = binding.get("target") if isinstance(binding, dict) else None
            if not isinstance(target, dict):
                continue
            entity_id = target.get("entity_id")
            if isinstance(entity_id, str) and entity_id:
                ids.append(entity_id)
            entity_ids = target.get("entity_ids")
            if isinstance(entity_ids, list):
                ids.extend(v for v in entity_ids if isinstance(v, str) and v)
    return ids


def diagram_member_text(
    diag: DiagramRecord,
    *,
    local_names: Iterable[str],
    name_of: Callable[[str], str | None],
) -> str:
    """Space-joined, de-duplicated names of the entities a diagram contains or links to.

    ``local_names`` are the names of diagram-local entities (resolved by the caller from
    ``host_diagram_id``); bound workspace entities are resolved via ``name_of``. The
    result feeds the diagram FTS index so a diagram is discoverable by its members' names.
    """
    bound_names = (name_of(entity_id) for entity_id in diagram_bound_entity_ids(diag.extra))
    seen: set[str] = set()
    ordered: list[str] = []
    for name in (*local_names, *(n for n in bound_names if n)):
        if name and name not in seen:
            seen.add(name)
            ordered.append(name)
    return " ".join(ordered)


def extract_diagram_entities(diag: DiagramRecord, scope: HeldRecordScope) -> list[EntityRecord]:
    """Extract diagram-only EntityRecords from a diagram's diagram-entities frontmatter.

    Recognises both canonical 'id' and diagram-specific 'node_id' (GSN format).
    Sets display_alias to the local_id so SVG alias matching works.
    Skips connection-like items (those with source/target but no id/node_id).

    Only the keys *scope* names hold records. For its workspace types the artifact_id is the bare local_id
    (a canonical ``CLF@epoch.random.slug``); otherwise it is the qualified
    ``{diagram_id}#{entity_type}/{local_id}`` form.  ``host_diagram_id`` is always set
    to the owning diagram for both scopes.
    """
    diagram_entities = diag.extra.get("diagram-entities")
    if not isinstance(diagram_entities, dict):
        return []
    result: list[EntityRecord] = []
    named_by = dict(scope.named_by)
    for entity_type, items in diagram_entities.items():
        if entity_type not in scope.keys or not isinstance(items, list):
            continue
        is_workspace = entity_type in scope.workspace_types
        naming_field = named_by.get(entity_type, "label")
        for item in items:
            if not isinstance(item, dict):
                continue
            if _is_connection_item(item):
                continue
            local_id = _diagram_local_id(item)
            if not local_id:
                continue
            artifact_id = local_id if is_workspace else held_record_id(diag.artifact_id, entity_type, local_id)
            name = str(
                item.get(naming_field) or item.get("label") or item.get("text") or item.get("name") or local_id
            )
            content_text = _diagram_entity_content_text(item)
            result.append(
                EntityRecord(
                    artifact_id=artifact_id,
                    artifact_type=entity_type,
                    name=name,
                    version=diag.version,
                    status=diag.status,
                    domain=diag.diagram_type,
                    subdomain=entity_type,
                    path=diag.path,
                    keywords=(),
                    extra={k: v for k, v in item.items() if not isinstance(v, list)},
                    content_text=content_text,
                    display_blocks={},
                    display_label=name,
                    display_alias=local_id,
                    host_diagram_id=diag.artifact_id,
                )
            )
    return result


def diagram_local_to_full(diag: DiagramRecord, scope: HeldRecordScope) -> dict[str, str]:
    """Map each diagram-entity local id to its canonical artifact_id.

    For workspace-scoped entity types, the local_id IS the canonical id.
    For diagram-scoped entity types, the canonical id is ``{diagram_id}#{entity_type}/{local_id}``.
    """
    diagram_entities = diag.extra.get("diagram-entities")
    if not isinstance(diagram_entities, dict):
        return {}
    result: dict[str, str] = {}
    for entity_type, items in diagram_entities.items():
        if entity_type not in scope.keys or not isinstance(items, list):
            continue
        is_workspace = entity_type in scope.workspace_types
        for item in items:
            if not isinstance(item, dict):
                continue
            local_id = _diagram_local_id(item)
            if not local_id:
                continue
            result[local_id] = local_id if is_workspace else held_record_id(diag.artifact_id, entity_type, local_id)
    return result


#: What separates a diagram's id from the id of a connection it holds, in that connection's record id.
HELD_CONNECTION_MARK = "#conn/"


def _diagram_connection_record(
    kc: Mapping[str, object], diag: DiagramRecord, local_to_full: dict[str, str], relation_type: str,
) -> ConnectionRecord | None:
    """Build one ConnectionRecord from a connection row, or None if incomplete.

    Accepts both canonical 'source'/'target' and GSN-style 'source_id'/'target_id'.
    Generates a stable local_id from endpoints when no explicit 'id' is given. A row stating no type is of
    *relation_type*, the type's own, where it has one. The multiplicity it states at each end is the record's.
    """
    local_id = held_connection_id(kc)
    conn_type = str(kc.get("conn_type") or relation_type)
    if local_id is None or not conn_type:
        return None
    source_local = str(kc.get("source") or kc.get("source_id") or "")
    target_local = str(kc.get("target") or kc.get("target_id") or "")
    return ConnectionRecord(
        artifact_id=f"{diag.artifact_id}{HELD_CONNECTION_MARK}{local_id}",
        source=local_to_full.get(source_local, f"{diag.artifact_id}#unknown/{source_local}"),
        target=local_to_full.get(target_local, f"{diag.artifact_id}#unknown/{target_local}"),
        conn_type=conn_type,
        version=diag.version,
        status=diag.status,
        path=diag.path,
        extra={},
        content_text="",
        src_multiplicity=str(kc.get("src_multiplicity") or ""),
        tgt_multiplicity=str(kc.get("tgt_multiplicity") or ""),
    )


def held_connection_rows(diag: DiagramRecord) -> dict[str, Mapping[str, object]]:
    """Each connection *diag* holds, as its row states it, by its id within the diagram (`held_connection_id`).

    Two sources are read: the top-level 'connections' key (canonical format), and connection-like items
    inside 'diagram-entities' sub-keys (GSN/assurance format, where edges sit alongside nodes). The one
    reading of where a diagram keeps the connections it holds: its records are built from these rows, and a
    picture's reader asks them what a record does not carry (a role, the words on the line).
    """
    listed = diag.extra.get("connections")
    rows = [kc for kc in listed if isinstance(kc, dict)] if isinstance(listed, list) else []
    diagram_entities = diag.extra.get("diagram-entities")
    if isinstance(diagram_entities, dict):
        rows.extend(
            item for items in diagram_entities.values() if isinstance(items, list)
            for item in items if isinstance(item, dict) and _is_connection_item(item)
        )
    return {local_id: row for row in rows if (local_id := held_connection_id(row)) is not None}


def extract_diagram_connections(diag: DiagramRecord, scope: HeldRecordScope) -> list[ConnectionRecord]:
    """The ConnectionRecord of each connection *diag* holds (`held_connection_rows`).

    Each source/target local ID is resolved via diagram_local_to_full.
    """
    local_to_full = diagram_local_to_full(diag, scope)
    return [
        rec for kc in held_connection_rows(diag).values()
        if (rec := _diagram_connection_record(kc, diag, local_to_full, scope.relation_type)) is not None
    ]
