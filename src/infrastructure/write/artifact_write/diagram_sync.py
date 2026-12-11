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
from ._sync_ownership import kept_by_hand, not_redrawn
from .boundary import assert_engagement_write_root
from .coerce import as_optional_str_list
from .diagram_edit import edit_diagram
from .diagram_generated_body import further_drawings_of, generated_body, instance_statements
from .diagram_membership import is_scope_bound
from .diagram_reconciled_groupings import authored_groupings_read, members_naming_nothing
from .diagram_recorded_entities import (
    CarriedReferences,
    entities_that_left,
    removed_from_the_record,
    without_the_drawings_of,
)
from .parse_existing import ParsedDiagram, parse_diagram_file
from .types import SyncDiagramToModelResult, WriteResult


def _refuse_stated_references(parsed: ParsedDiagram) -> None:
    """Refuse a stated reference set where a refresh will regenerate the body.

    A regenerated body decides its own references, so a stated set would be computed over and
    silently lost. A hand-drawn diagram keeps its body and takes a stated set.
    """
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
    assert_write_root: Callable[[Path], None] = assert_engagement_write_root,
) -> SyncDiagramToModelResult:
    """Refresh a diagram according to its ownership kind (see module-level dispatch matrix), in the repository
    *assert_write_root* admits: an engagement's, or the enterprise's on the admin path.

    *entity_ids* / *connection_ids* state what the diagram's reference lists should hold. They are
    honoured where a refresh keeps a hand-drawn body verbatim: there the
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

    scope_bound = is_scope_bound(parsed)
    if scope_bound or not _reconciled_from_the_model(parsed, verifier):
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
        keeps_body = False
        if entity_ids is not None or connection_ids is not None:
            from src.infrastructure.diagram_body_ownership import written_by_hand  # noqa: PLC0415 - cycle

            keeps_body = not scope_bound and written_by_hand(
                fm, parsed.puml_body, repo=store, repo_root=repo_root,
                diagram_types=verifier.runtime_catalogs.diagram_types,
            ) is not None
            if not keeps_body:
                _refuse_stated_references(parsed)
        respelled_entity_ids, respelled_connection_ids = (None, None) if scope_bound else (
            current_reference_spellings(as_optional_str_list(fm.get("entity-ids-used")) or [], store),
            current_reference_spellings(as_optional_str_list(fm.get("connection-ids-used")) or [], store),
        )
        write_result = edit_diagram(
            assert_write_root=assert_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=artifact_id,
            # A stated list is the caller's and is kept whole. The stored lists are carried, respelled:
            # where this refresh draws the body again — a diagram rendered from its own elements — an
            # entity nothing binds any more leaves the record, as the refusal above promises.
            entity_ids_used=entity_ids,
            connection_ids_used=connection_ids,
            carried_references=None if scope_bound else CarriedReferences(
                respelled_entity_ids, respelled_connection_ids,
            ),
            # A refresh is the user asking for the picture to be rebuilt, so the generated
            # ranking is recomputed here and only here. Hand-placed hidden links still
            # survive it — the optimizer replaces its own block, never anyone else's.
            rebuild_layout=not keeps_body,
            dry_run=dry_run,
        )
        dropped_entities, dropped_connections = (
            _no_longer_recorded(fm, write_result) if scope_bound
            else removed_from_the_record(write_result)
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
        assert_write_root=assert_write_root,
    )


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
    assert_write_root: Callable[[Path], None] = assert_engagement_write_root,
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
    assert_write_root(repo_root)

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
    recorded_and_gone = list(removed_conn_ids)
    puml_entity_records, unresolved_aliases = infer_entities_from_puml(parsed.puml_body, store)
    puml_conn_records, inferred_removed_conn_ids = infer_connections_from_puml(parsed.puml_body, store)

    entity_records = dedupe_entities([*puml_entity_records, *fm_entity_records])
    conn_records = dedupe_connections([*puml_conn_records, *fm_conn_records])
    removed_conn_ids = list(dict.fromkeys([*removed_conn_ids, *inferred_removed_conn_ids]))

    references_stated = entity_ids is not None or connection_ids is not None
    why = kept_by_hand(
        parsed, store=store, repo_root=repo_root, verifier=verifier, removed_entity_ids=removed_entity_ids,
        removed_connection_ids=recorded_and_gone, unresolved_aliases=unresolved_aliases,
    ) if entity_records or references_stated else None
    if references_stated and why is None:
        _refuse_stated_references(parsed)

    if not entity_records and why is None:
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

    # An entity the model no longer holds takes what the diagram states of its drawings with it, and so
    # does a box's member that names nothing the diagram holds.
    stated = instance_statements(parsed)
    boxes = authored_groupings_read(fm, parsed.puml_body, entity_records)
    left = entities_that_left(existing_entity_ids, [record.artifact_id for record in entity_records])
    gone = list(dict.fromkeys([
        *left, *members_naming_nothing(boxes, entity_records, further_drawings_of(stated, entity_records)),
    ]))
    leaving: list[str] = []
    instances, kept_boxes = without_the_drawings_of(gone, statements=stated, groupings=boxes, warnings=leaving)
    restated = instances if left else None
    authored_groupings = kept_boxes or []
    # Reported on both paths below: a hand-laid-out diagram goes out of date the same way, and
    # keeping its body verbatim is a reason to say so, not a reason to stay quiet.
    staleness_warnings = _undrawn_connection_report(store, entity_records, conn_records)

    if why is not None:
        # A picture drawn by hand — marked manual-layout, or drawing what its generated body would not:
        # reconcile the BINDINGS against the model, keep the body verbatim, and say what was not redrawn.
        write_result = edit_diagram(
            assert_write_root=assert_write_root,
            repo_root=repo_root,
            verifier=verifier,
            clear_repo_caches=clear_repo_caches,
            artifact_id=artifact_id,
            # A stated set wins here, and only here: the body is kept verbatim, so the lists are a
            # claim about a drawing this call does not touch. Correcting them otherwise means
            # resending the whole body — 13 to 22 KB of hand-laid layout on the diagrams this was
            # reported from, which is past what a tool call carries.
            entity_ids_used=[e.artifact_id for e in entity_records] if entity_ids is None else entity_ids,
            connection_ids_used=[c.artifact_id for c in conn_records] if connection_ids is None else connection_ids,
            authored_groupings=authored_groupings,
            dry_run=dry_run,
            diagram_entities=restated,
        )
        return SyncDiagramToModelResult(
            wrote=write_result.wrote,
            path=write_result.path,
            artifact_id=write_result.artifact_id,
            content=write_result.content,
            warnings=[*write_result.warnings, *leaving, *staleness_warnings, not_redrawn(why)],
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
        assert_write_root=assert_write_root,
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
        diagram_entities=restated,
    )

    return SyncDiagramToModelResult(
        wrote=write_result.wrote,
        path=write_result.path,
        artifact_id=write_result.artifact_id,
        content=write_result.content,
        warnings=[*write_result.warnings, *leaving, *staleness_warnings],
        verification=write_result.verification,
        removed_entity_ids=removed_entity_ids,
        removed_connection_ids=removed_conn_ids,
        deleted_diagram=False,
    )
