"""Diagram refresh / sync — dispatch by diagram ownership.

Refresh semantics vary by diagram kind.  The invariant is that a refresh
*never* silently deletes or blanks a diagram.  Unknown/unsupported combinations
fail without modifying any file.

Dispatch matrix (kind → refresh-op, empty-result, deletion-allowed):

  Model-backed (has ``scoped-by`` / projector):
    refresh = re-run the diagram-type projector;
    empty   = valid empty view OR explicit error;
    delete  = NEVER, not even on empty inference.

  ArchiMate reconcile (explicit refs, no projector):
    refresh = reconcile refs + regenerate PUML;
    empty   = keep diagram, report unresolved refs;
    delete  = only on an explicit delete intent, never silently.

  Standalone (explicit diagram-entities):
    refresh = re-render from stored entities;
    empty   = keep diagram;
    delete  = no.

``sync_diagram_to_model`` in this module implements the ArchiMate-reconcile
path only.  Model-backed (scope-bound) diagrams must be refreshed via
``refresh_diagram``; passing a scope-bound diagram to ``sync_diagram_to_model``
raises ValueError.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from src.application.repo_path_helpers import diagram_source_root
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.drawn_relations import diagram_body_is_reconcile_owned
from src.domain.artifact_id import stable_conn_id, stable_id
from src.domain.ontology_representation.artifact_types import ConnectionRecord, EntityRecord
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.rendering.diagram_selection import connections_among
from src.infrastructure.write.artifact_write.named_diagram import diagram_a_write_names

from ._diagram_layout_write import left_for_the_upgrade
from ._sync_helpers import (
    LookupStore,
    current_reference_spellings,
    dedupe_connections,
    dedupe_entities,
    infer_connections_from_puml,
    infer_entities_from_puml,
    resolve_connections,
    resolve_entities,
)
from .boundary import assert_engagement_write_root
from .coerce import as_optional_str_list
from .diagram_edit import edit_diagram
from .diagram_generated_body import further_drawings_of, generated_body, instance_statements
from .diagram_membership import is_scope_bound
from .parse_existing import ParsedDiagram, parse_diagram_file
from .types import SyncDiagramToModelResult, WriteResult


def _refuse_stated_references_unless_body_is_kept(parsed: ParsedDiagram) -> None:
    """Refuse a stated reference set where a refresh will regenerate the body.

    A regenerated body decides its own references, so a stated set would be computed over and
    silently lost. Only a hand-laid diagram keeps its body verbatim, and there a stated set is the
    one way to correct the lists without resending the drawing.
    """
    if parsed.frontmatter.get("manual-layout") is True:
        return
    if is_scope_bound(parsed):
        raise ValueError(
            "entity_ids/connection_ids cannot be stated for a sync of a model-backed diagram: it is "
            "re-projected from its scope binding, which decides what it draws and therefore what it "
            "records. Change the binding's target instead."
        )
    raise ValueError(
        "entity_ids/connection_ids cannot be stated for a sync of this diagram: the sync regenerates "
        "its body, and the reference lists follow what that body draws. Omit them and the sync "
        "records what it drew, or pass entity_ids/connection_ids with a literal puml to state both."
    )


def _no_longer_recorded(stored: Mapping[str, object], written: WriteResult) -> tuple[list[str], list[str]]:
    """The entities and connections a re-projection stopped recording, as the stored lists spelled them.

    Reported the way the reconcile reports what it removed: a refresh may stop recording something, and
    must not do it without saying so.
    """
    now = (
        parse_frontmatter(written.content) if written.content is not None
        else parse_diagram_file(written.path).frontmatter
    )

    def gone(key: str, identity: Callable[[str], str]) -> list[str]:
        kept = {identity(reference) for reference in as_optional_str_list(now.get(key)) or []}
        return [r for r in as_optional_str_list(stored.get(key)) or [] if identity(r) not in kept]

    return gone("entity-ids-used", stable_id), gone("connection-ids-used", stable_conn_id)


def _reconciled_from_the_model(parsed: ParsedDiagram, verifier: ArtifactVerifier) -> bool:
    """Whether the ArchiMate reconcile refreshes this diagram — the verifier's question, asked of the same owner."""
    return diagram_body_is_reconcile_owned(parsed.frontmatter, verifier.runtime_catalogs.diagram_types)


def refresh_diagram(
    *,
    repo_root: Path,
    store: LookupStore,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    dry_run: bool,
    entity_ids: list[str] | None = None,
    connection_ids: list[str] | None = None,
) -> SyncDiagramToModelResult:
    """Refresh a diagram according to its ownership kind (see module-level dispatch matrix).

    *entity_ids* / *connection_ids* state what the diagram's reference lists should hold. They are
    honoured only where a refresh keeps the body verbatim, which is a hand-laid diagram: there the
    body is the truth and the lists are a claim about it, so a caller can correct the claim without
    resending the drawing. Where a refresh regenerates the body, the lists follow what it draws and
    the request is refused rather than overridden.

    Model-backed (scope-bound) diagrams are re-projected from the model — they are
    NEVER deleted.  ArchiMate-reconcile diagrams are delegated to sync_diagram_to_model.
    The ``store`` parameter is only used on the ArchiMate-reconcile path.
    """
    _find = verifier.registry.find_file_by_id if verifier.registry is not None else None
    diagram_path = diagram_a_write_names(repo_root, artifact_id, _find)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found under {diagram_source_root(repo_root)}")

    parsed = parse_diagram_file(diagram_path)

    if entity_ids is not None or connection_ids is not None:
        _refuse_stated_references_unless_body_is_kept(parsed)
    if is_scope_bound(parsed) or not _reconciled_from_the_model(parsed, verifier):
        # A diagram the model reconcile does not own is re-rendered from stored state: scope-bound,
        # rendered from its own records, drawn from the assurance store, or of a type no module here
        # describes. The last was reconciled as ArchiMate and failed on its unregistered type.
        # Neither is ever deleted by a refresh — deletion requires an explicit call.
        #
        # The reference lists are passed so their *spellings* can be brought up to date. This branch
        # used to pass neither, so `entity-ids-used` survived byte for byte and a reference naming an
        # artifact by a slug it had dropped stayed wrong forever: the verifier reported it (W305),
        # told the author to rewrite it, and no operation would. The reconcile branch below has
        # always corrected them, as a side effect of resolving each id to its record.
        #
        # Spellings only — `current_reference_spellings` returns the same ids in the same order, so
        # this adds no membership and removes none, which a refresh must never do.
        #
        # Not for a scope-bound diagram. Its lists are not an author's: the projection decides what it
        # draws and the edit records that. Stated here, the stored lists read as the caller's own and
        # were kept whole, so an entity that had left the scope stayed referenced and undeletable.
        fm = parsed.frontmatter
        respelled_entity_ids, respelled_connection_ids = (None, None) if is_scope_bound(parsed) else (
            current_reference_spellings(as_optional_str_list(fm.get("entity-ids-used")) or [], store),
            current_reference_spellings(as_optional_str_list(fm.get("connection-ids-used")) or [], store),
        )
        write_result = edit_diagram(
        assert_write_root=assert_engagement_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=artifact_id,
            entity_ids_used=respelled_entity_ids,
            connection_ids_used=respelled_connection_ids,
            # A refresh is the user asking for the picture to be rebuilt, so the generated
            # ranking is recomputed here and only here. Hand-placed hidden links still
            # survive it — the optimizer replaces its own block, never anyone else's.
            rebuild_layout=True,
            dry_run=dry_run,
        )
        dropped_entities, dropped_connections = (
            _no_longer_recorded(fm, write_result) if is_scope_bound(parsed) else ([], [])
        )
        return SyncDiagramToModelResult(
            wrote=write_result.wrote,
            path=write_result.path,
            artifact_id=write_result.artifact_id,
            content=write_result.content,
            warnings=write_result.warnings,
            verification=write_result.verification,
            removed_entity_ids=dropped_entities,
            removed_connection_ids=dropped_connections,
            deleted_diagram=False,
        )

    return sync_diagram_to_model(
        entity_ids=entity_ids,
        connection_ids=connection_ids,
        repo_root=repo_root,
        store=store,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        dry_run=dry_run,
    )


def _reconciled_authored_groupings(
    fm: dict,
    puml_body: str,
    entity_records: list,
    further_drawings: frozenset[str],
) -> tuple[list[dict[str, object]], list[str]]:
    """The diagram's authored groupings, reconciled against the surviving entities.

    A member is an entity or one of its *further_drawings* — an occurrence the diagram states of an
    entity that survives. Read against the entities alone, a box of second drawings lost every
    member and was removed, with a warning that they had left a diagram still stating them.

    Frontmatter ``authored-groupings`` is authoritative once present. A diagram that
    predates the field migrates its hand-authored grouping rectangles out of the
    body — labeled, alias-less rectangles whose label is NOT one the generator
    produces (element-type plurals, domain titles). Members that left the diagram
    are dropped WITH a warning; an emptied grouping is removed with a warning,
    never silently.
    """
    from src.application.puml_grouping_parsing import parse_labeled_groupings  # noqa: PLC0415
    from src.domain.artifact_id import stable_id  # noqa: PLC0415
    from src.domain.diagrams.recorded_references import pruned_groupings  # noqa: PLC0415

    raw = fm.get("authored-groupings")
    if isinstance(raw, list):
        source: list[dict[str, object]] = [dict(group) for group in raw if isinstance(group, dict)]
    else:
        source = _captured_authored_groupings(puml_body, entity_records, parse_labeled_groupings)

    surviving_short = {stable_id(record.artifact_id) for record in entity_records}
    pruned = pruned_groupings(
        source, lambda member: stable_id(member) in surviving_short or member in further_drawings,
    )
    warnings = [
        f"authored grouping '{label}': member {member} left the diagram and was dropped"
        for label, member in pruned.dropped_members
    ] + [
        f"authored grouping '{label}' removed — all its members left the diagram"
        for label in pruned.emptied_labels
    ]
    return pruned.groupings, warnings


def _captured_authored_groupings(puml_body: str, entity_records: list, parse) -> list[dict[str, object]]:
    """Migrate hand-authored grouping rectangles from a body into structured form."""
    from src.application.artifacts.parsing import normalize_puml_alias  # noqa: PLC0415
    from src.domain.diagrams.recorded_references import GROUPING_MEMBERS_KEY  # noqa: PLC0415
    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415
    from src.infrastructure.rendering.archimate_entity_declarations import (  # noqa: PLC0415
        ordered_entity_type_groups,
    )

    generated_labels = {label for label, _ in ordered_entity_type_groups(list(entity_records), get_module_registry())}
    generated_labels |= {str(getattr(record, "domain", "") or "").title() for record in entity_records}
    id_by_alias = {
        normalize_puml_alias(record.display_alias): record.artifact_id
        for record in entity_records
        if record.display_alias
    }
    captured: list[dict[str, object]] = []
    for grouping in parse(puml_body):
        if grouping.label in generated_labels:
            continue
        member_ids = [id_by_alias[alias] for alias in grouping.member_aliases if alias in id_by_alias]
        if member_ids:
            captured.append(
                {"label": grouping.label, "stereotype": grouping.stereotype,
                 GROUPING_MEMBERS_KEY: member_ids}
            )
    return captured


def _undrawn_connection_report(
    store: LookupStore,
    entity_records: list[EntityRecord],
    conn_records: list[ConnectionRecord],
) -> list[str]:
    """Say which model connections between two elements the diagram draws are missing from it.

    A reconcile converges in one direction only: it drops what the model no longer has and never
    adopts what the model has gained. That is deliberate — the entity set is the authored thing and
    the picture is the author's, and a bulk delete auto-syncs every dependent diagram, so adopting
    would redraw curated views as a side effect of unrelated maintenance.

    What was wrong is that the other direction was *silent*. A relation added between two elements
    already on the diagram left it out of date, and a sync answered success over a picture that no
    longer said what the model said. So it is reported and not applied: adopting these is one edit,
    stating ``entity_ids``, and that edit is the author's to make.

    Asked through ``connections_among``, which owns "what a diagram of these entities draws" — the
    same rule ``artifact_create_diagram`` and the membership path apply, so this cannot disagree
    with what adopting them would produce. Compared in stable form, because a short and a full
    spelling of an id name the same connection.
    """
    drawn = {stable_conn_id(record.artifact_id) for record in conn_records}
    undrawn = [
        connection_id
        for connection_id in connections_among(store, [record.artifact_id for record in entity_records])
        if stable_conn_id(connection_id) not in drawn
    ]
    if not undrawn:
        return []
    listed = "\n".join(f"  - {connection_id}" for connection_id in undrawn)
    return [
        f"model connections among this diagram's entities that it does not draw ({len(undrawn)}):\n"
        f"{listed}\n"
        "Pass entity_ids with this diagram's current entity list to adopt them into the picture."
    ]


def sync_diagram_to_model(
    *,
    repo_root: Path,
    store: LookupStore,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    dry_run: bool,
    entity_ids: list[str] | None = None,
    connection_ids: list[str] | None = None,
) -> SyncDiagramToModelResult:
    """Reconcile an ArchiMate-reconcile diagram against the current model state.

    Reads ``entity-ids-used`` and ``connection-ids-used`` from the diagram's
    frontmatter, looks up each ID in the store, and drops any that no longer
    exist. Renamed entities are detected by matching the stable prefix
    (``TYPE@timestamp.random``) so a name change updates the reference rather
    than removing the entity. Surviving records are passed to
    ``generate_puml_body`` so names are always current.

    Raises ValueError for scope-bound (model-backed) diagrams — use
    ``refresh_diagram`` for those.
    """
    assert_engagement_write_root(repo_root)

    _find = verifier.registry.find_file_by_id if verifier.registry is not None else None
    diagram_path = diagram_a_write_names(repo_root, artifact_id, _find)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found under {diagram_source_root(repo_root)}")

    parsed = parse_diagram_file(diagram_path)
    fm = parsed.frontmatter

    if is_scope_bound(parsed):
        raise ValueError(
            f"Diagram '{artifact_id}' is model-backed (scope-bound). "
            "Use refresh_diagram() — sync_diagram_to_model must not be called on projector-owned diagrams."
        )

    if (left_alone := left_for_the_upgrade(fm, diagram_path, artifact_id)) is not None:
        return left_alone

    existing_entity_ids: list[str] = as_optional_str_list(fm.get("entity-ids-used")) or []
    existing_conn_ids: list[str] = as_optional_str_list(fm.get("connection-ids-used")) or []

    fm_entity_records, removed_entity_ids = resolve_entities(existing_entity_ids, store)
    fm_conn_records, removed_conn_ids = resolve_connections(existing_conn_ids, store)
    puml_entity_records, _unresolved_aliases = infer_entities_from_puml(parsed.puml_body, store)
    puml_conn_records, inferred_removed_conn_ids = infer_connections_from_puml(parsed.puml_body, store)

    entity_records = dedupe_entities([*puml_entity_records, *fm_entity_records])
    conn_records = dedupe_connections([*puml_conn_records, *fm_conn_records])
    removed_conn_ids = list(dict.fromkeys([*removed_conn_ids, *inferred_removed_conn_ids]))

    if not entity_records:
        # All referenced entities are unresolved. Preserve the diagram — silent
        # deletion violates the refresh-never-deletes contract.  The caller must
        # explicitly delete the diagram if that is the intent.
        return SyncDiagramToModelResult(
            wrote=False,
            path=diagram_path,
            artifact_id=artifact_id,
            content=None,
            warnings=["All referenced entities are unresolved; diagram preserved. Delete explicitly if intended."],
            verification={"path": str(diagram_path), "file_type": "diagram", "valid": True, "issues": []},
            removed_entity_ids=removed_entity_ids,
            removed_connection_ids=removed_conn_ids,
            deleted_diagram=False,
        )

    instances = instance_statements(parsed)
    authored_groupings, grouping_warnings = _reconciled_authored_groupings(
        fm, parsed.puml_body, entity_records, further_drawings_of(instances, entity_records),
    )
    # Reported on both paths below: a hand-laid-out diagram goes out of date the same way, and
    # keeping its body verbatim is a reason to say so, not a reason to stay quiet.
    staleness_warnings = _undrawn_connection_report(store, entity_records, conn_records)

    if fm.get("manual-layout") is True:
        # A hand-tuned picture the user has ruled better than any regeneration:
        # reconcile the BINDINGS against the model, keep the body verbatim.
        write_result = edit_diagram(
        assert_write_root=assert_engagement_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=artifact_id,
            # A stated set wins here, and only here: the body is kept verbatim, so the lists are a
            # claim about a drawing this call does not touch. Correcting them otherwise means
            # resending the whole body — 13 to 22 KB of hand-laid layout on the diagrams this was
            # reported from, which is past what a tool call carries.
            entity_ids_used=entity_ids or [e.artifact_id for e in entity_records],
            connection_ids_used=connection_ids or [c.artifact_id for c in conn_records],
            authored_groupings=authored_groupings,
            dry_run=dry_run,
        )
        return SyncDiagramToModelResult(
            wrote=write_result.wrote,
            path=write_result.path,
            artifact_id=write_result.artifact_id,
            content=write_result.content,
            warnings=[*write_result.warnings, *grouping_warnings, *staleness_warnings,
                      "manual-layout: body kept verbatim; bindings reconciled only"],
            verification=write_result.verification,
            removed_entity_ids=removed_entity_ids,
            removed_connection_ids=removed_conn_ids,
            deleted_diagram=False,
        )

    puml = generated_body(
        parsed, entity_records, conn_records, repo_root=repo_root, verifier=verifier,
        groupings=authored_groupings, instances=instances,
    )

    write_result = edit_diagram(
        assert_write_root=assert_engagement_write_root,
        repo_root=repo_root,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        puml=puml,
        rebuild_layout=True,  # reconciling against the model is a deliberate rebuild of the picture
        entity_ids_used=[e.artifact_id for e in entity_records],
        connection_ids_used=[c.artifact_id for c in conn_records],
        authored_groupings=authored_groupings,
        dry_run=dry_run,
    )

    return SyncDiagramToModelResult(
        wrote=write_result.wrote,
        path=write_result.path,
        artifact_id=write_result.artifact_id,
        content=write_result.content,
        warnings=[*write_result.warnings, *grouping_warnings, *staleness_warnings],
        verification=write_result.verification,
        removed_entity_ids=removed_entity_ids,
        removed_connection_ids=removed_conn_ids,
        deleted_diagram=False,
    )
