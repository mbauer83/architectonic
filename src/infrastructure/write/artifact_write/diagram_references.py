"""Diagram reference-ID inference helpers."""

from functools import lru_cache
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.artifacts.parsing import extract_declared_puml_aliases
from src.domain.artifact_id import (
    canonical_ids_by_stem,
    stable_conn_id,
    stable_id,
)
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.diagrams.recorded_references import body_contradicts_reference
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.diagram_type_registry import find_renderer
from src.infrastructure.write.artifact_write.single_write import root_apart_from_this_write

from ._artifact_deduplication import repository_apart_from_this_write

if TYPE_CHECKING:
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry


@lru_cache(maxsize=1)
def _registry():
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415, process_runtime_catalogs

    return get_module_registry()


@lru_cache(maxsize=1)
def _symmetric_conn_types() -> frozenset[str]:
    return frozenset(
        str(name)
        for name, info in _registry().all_connection_types().items()
        if getattr(info, "symmetric", False)
    )


def _collect_diagram_renderer_references(
    diagram_type: str,
    repo_root: Path,
    diagram_entities: dict[str, object],
    diagram_connections: list[dict[str, object]] | None,
    bindings: list[dict[str, object]] | None = None,
) -> tuple[list[str] | None, list[str] | None]:
    from src.domain.ontology_representation.renderer_capabilities import (  # noqa: PLC0415
        ModelReferencingDiagramRenderer,
    )

    renderer = find_renderer(diagram_type)
    # One `isinstance`, in the one place that asks. `collect_references` used to be required of every
    # renderer, so twelve of the thirteen implementations existed only to answer "nothing" — seven of
    # them with the same four lines. A renderer whose diagram-owned data names no model artifact says
    # so by not implementing the capability.
    if renderer is None or not isinstance(renderer, ModelReferencingDiagramRenderer):
        return None, None
    refs = renderer.collect_references(
        diagram_type,
        root_apart_from_this_write(repo_root),  # the model the diagram is drawn from, not the stage
        diagram_entities=diagram_entities,
        diagram_connections=diagram_connections,
        bindings=bindings,
    )
    entity_ids = list(refs.entity_ids) or None
    connection_ids = list(refs.connection_ids) or None
    return entity_ids, connection_ids


def full_entity_spellings(ids: list[str] | None, registry: "ArtifactRegistry | None") -> list[str] | None:
    """*ids* as a caller gave them, each short id (``PREFIX@epoch.random``) replaced by its full id.

    The boundary normalisation for references a caller states. A short id is a legitimate way to name an
    entity, but recorded beside the full id a body's inference finds, it made every element appear twice
    in ``entity-ids-used`` (B83). Identity is the stem (``canonical_ids_by_stem``); a stem two tiers both
    hold is left as given rather than resolved to one of them by guess.
    """
    if ids is None or registry is None:
        return ids
    by_stem = canonical_ids_by_stem(registry.entity_ids())
    spelled: list[str] = []
    for artifact_id in ids:
        candidates = by_stem.get(stable_id(artifact_id), set())
        full = next(iter(candidates)) if len(candidates) == 1 else artifact_id
        if full not in spelled:
            spelled.append(full)
    return spelled


def _merge_reference_ids(
    explicit: list[str] | None,
    collected: list[str] | None,
) -> list[str] | None:
    if explicit is None and collected is None:
        return None
    merged: list[str] = []
    for group in (explicit or [], collected or []):
        for value in group:
            if value not in merged:
                merged.append(value)
    return merged


def _prune_unknown_references(
    registry: "ArtifactRegistry | None",
    entity_ids: list[str] | None,
    connection_ids: list[str] | None,
) -> tuple[list[str] | None, list[str] | None]:
    """Drop references to entities/connections that no longer resolve.

    After an entity is renamed (slug change) or deleted, a diagram's cached entity-ids-used /
    connection-ids-used can point at ids that no longer exist, which makes the diagram fail
    verification (E301/E302) and become unwritable. Pruning lets a re-projection self-heal.
    The registry spans both repo roots, so valid enterprise/global references are preserved;
    pruning is skipped when the registry is unavailable or its id set is empty so a cold or
    partial index can never strip valid references.
    """
    if registry is None:
        return entity_ids, connection_ids
    valid_short_entities = {stable_id(e) for e in registry.entity_ids()}
    valid_short_connections = {stable_conn_id(c) for c in registry.connection_ids()}
    pruned_entities = (
        [e for e in entity_ids if stable_id(e) in valid_short_entities]
        if entity_ids and valid_short_entities
        else entity_ids
    )
    pruned_connections = (
        [c for c in connection_ids if stable_conn_id(c) in valid_short_connections]
        if connection_ids and valid_short_connections
        else connection_ids
    )
    return pruned_entities, pruned_connections


def _normalize_standard_alias(artifact_id: str) -> str:
    parts = artifact_id.split(".")
    if len(parts) < 2 or "@" not in parts[0]:
        return ""
    prefix = parts[0].split("@", 1)[0]
    return normalize_puml_alias(f"{prefix}_{parts[1]}")


def _alias_entity_lookup(repo_root: Path) -> dict[str, str]:
    repo = repository_apart_from_this_write(repo_root)
    alias_map: dict[str, str] = {}
    for entity in repo.list_entities():
        if entity.display_alias:
            alias_map.setdefault(normalize_puml_alias(entity.display_alias), entity.artifact_id)
        std_alias = _normalize_standard_alias(entity.artifact_id)
        if std_alias:
            alias_map.setdefault(std_alias, entity.artifact_id)
    return alias_map


def _infer_reference_ids_from_puml(
    repo_root: Path,
    puml_body: str,
) -> tuple[list[str] | None, list[str] | None, frozenset[frozenset[str]]]:
    """Entity and connection ids a hand-supplied body references, via the ONE shared parser.

    Returns, third, the endpoint pairs the body draws something for that this could **not** name.
    Inference is not omniscient and never was; what is new is that it says so, because a reconcile
    that treats "I could not name it" as "the body does not draw it" would drop a reference the
    author did draw.

    This used to carry its own blind regex copy that read only macro calls and
    stereotype-labelled arrows, so a body drawn with bare arrows (the renderer's own output
    form) contributed no connection references at all. Untyped relations are resolved against
    the model exactly the way the reconcile resolves them (``resolve_untyped_relation``): one
    candidate wins, several are disambiguated by the drawn glyph, still-ambiguous stays
    uninferred rather than guessed.
    """
    from src.application.puml_relation_parsing import (  # noqa: PLC0415
        declared_relations,
        indirect_nesting_relations,
    )

    from ._sync_helpers import nesting_among, resolve_untyped_relation  # noqa: PLC0415

    repo = repository_apart_from_this_write(repo_root)
    alias_map = _alias_entity_lookup(repo_root)
    stereo_map = process_runtime_catalogs().ontology.archimate_stereotype_to_connection_type()

    entity_ids: list[str] = []
    for alias in sorted(extract_declared_puml_aliases(puml_body)):
        artifact_id = alias_map.get(normalize_puml_alias(alias))
        if artifact_id is not None and artifact_id not in entity_ids:
            entity_ids.append(artifact_id)

    all_connections = repo.list_connections()
    nests = nesting_among(repo)
    conn_index: dict[tuple[str, str, str], str] = {}
    reverse_conn_index: dict[tuple[str, str, str], str] = {}
    symmetric_types = _symmetric_conn_types()
    for conn in all_connections:
        conn_index[(conn.source, conn.target, conn.conn_type)] = conn.artifact_id
        if conn.conn_type in symmetric_types:
            reverse_conn_index[(conn.target, conn.source, conn.conn_type)] = conn.artifact_id

    connection_ids: list[str] = []
    undecided: set[frozenset[str]] = set()
    # The nesting beyond the immediate parent, which `declared_relations` reads one level of: a body
    # nesting C two levels inside A states that A contains C, so a stored composition A->C is drawn
    # by it. Without this the reconcile would take that pair to be undrawn.
    drawn = [*declared_relations(puml_body, stereo_map), *indirect_nesting_relations(puml_body)]
    for relation in drawn:
        src_id = alias_map.get(normalize_puml_alias(relation.source_alias))
        tgt_id = alias_map.get(normalize_puml_alias(relation.target_alias))
        if src_id is None or tgt_id is None:
            continue
        if relation.connection_type is not None:
            artifact_id = conn_index.get((src_id, tgt_id, relation.connection_type))
            if artifact_id is None and relation.connection_type in symmetric_types:
                artifact_id = reverse_conn_index.get((src_id, tgt_id, relation.connection_type))
        else:
            record = resolve_untyped_relation(src_id, tgt_id, relation.arrow, all_connections, nests)
            artifact_id = record.artifact_id if record is not None else None
        if artifact_id is None:
            undecided.add(frozenset((stable_id(src_id), stable_id(tgt_id))))
            continue
        if artifact_id not in connection_ids:
            connection_ids.append(artifact_id)

    return entity_ids or None, connection_ids or None, frozenset(undecided)


def reconcile_recorded_connections(
    *,
    caller_supplied: list[str] | None,
    stored: list[str] | None,
    drawn: list[str] | None,
    drawn_entity_ids: list[str] | None,
    undecided_pairs: frozenset[frozenset[str]] = frozenset(),
    recorded_entities: list[str] | None = None,
) -> list[str] | None:
    """What `connection-ids-used` should hold after an edit that replaced the body.

    *recorded_entities* is the diagram's entity list as the same edit leaves it, given where the edit
    took an entity off it: a reference naming an endpoint that is neither declared nor recorded any
    more is contradicted (`body_contradicts_reference`, second ground).

    `_merge_reference_ids` is right for combining a caller's own argument with what a *fresh*
    artifact's body draws — there is no stored value to carry. It is wrong for carrying a stored
    value across a body **replacement**: a connection the new body stopped drawing kept its
    reference, so the diagram went on claiming to draw a relation it did not. That corrupts a query
    surface — which views show this connection — and so corrupts impact analysis.

    What counts as a contradiction is `body_contradicts_reference`, in the domain, because
    verification asks the same question of a stored body and the two must not answer it
    differently. A stored reference is dropped only where the body positively contradicts it.

    **A caller who passes the set is stating it, so the stored value is not carried.** Reading a body
    is an inference and the conservative rule above is right for it; an explicit argument is not an
    inference and needs none. Without this, a diagram whose body cannot be attributed at all had no
    correctable path: a manual-layout ArchiMate body draws its relations as plain arrows with no
    stereotype, so nothing is ever contradicted, so every stored reference survived and the caller's
    list was merged *into* the wrong set rather than replacing it. Measured on a diagram re-cut from
    a landscape into a part analysis: it drew 11 relations, listed 108, and passing the 11 alongside
    the body left all 108 in place. `entity_ids` is already honoured in exactly this position, which
    is what made the asymmetry look unintended rather than chosen.
    """
    kept = _merge_reference_ids(caller_supplied, drawn)
    if stored is None or caller_supplied is not None:
        return kept
    declared_entities = {stable_id(e) for e in (drawn_entity_ids or [])}
    drawn_stable = {stable_conn_id(c) for c in (kept or [])}
    surviving = [
        reference for reference in stored
        if not body_contradicts_reference(
            reference,
            declared_entities=declared_entities,
            drawn_stable=drawn_stable,
            undecided_pairs=undecided_pairs,
            recorded_entities=None if recorded_entities is None else set(recorded_entities),
        )
    ]
    return _merge_reference_ids(surviving, kept)


def diagram_entities_are_authoritative(verifier, diagram_type: str) -> bool:
    """True when *diagram_type*'s own entity types make ``diagram_entities`` its body source.

    Asked of the diagram type (``body_is_rendered_from_diagram_entities``) rather than inferred from
    its declared diagram-owned entity types: a type may host its nodes in ``diagram_entities``
    without declaring types, and inferring left its edits writing new nodes over an unchanged body
    and picture. A type drawn from a store answers false: its nodes live in the store.
    ArchiMate-family types may carry ``diagram_entities`` purely as occurrence-binding
    metadata (WU-B3) on top of a hand-authored ``puml=`` body, so it must not be
    treated as a render trigger for them.
    """
    try:
        module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    except Exception:  # noqa: BLE001
        return False
    return bool(module is not None and module.body_is_rendered_from_diagram_entities)
