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

``refresh_diagram`` here is the dispatch, and the re-render of a diagram the model
reconcile does not own.  ``sync_diagram_to_model`` (``diagram_model_reconcile``) is the
ArchiMate-reconcile path only: model-backed (scope-bound) diagrams must be refreshed via
``refresh_diagram``, and passing one to ``sync_diagram_to_model`` raises ValueError.
"""

from collections.abc import Callable, Mapping
from pathlib import Path

from src.application.repo_path_helpers import diagram_source_root
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.drawn_relations import diagram_body_is_reconcile_owned
from src.domain.artifact_id import stable_conn_id, stable_id
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.write.artifact_write.named_diagram import diagram_a_write_names

from ._sync_helpers import LookupStore, current_reference_spellings
from .boundary import assert_engagement_write_root
from .coerce import as_optional_str_list
from .diagram_edit import edit_diagram
from .diagram_membership import is_scope_bound
from .diagram_model_reconcile import refuse_stated_references, sync_diagram_to_model
from .diagram_recorded_entities import CarriedReferences, removed_from_the_record
from .parse_existing import ParsedDiagram, parse_diagram_file
from .types import SyncDiagramToModelResult, WriteResult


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
                refuse_stated_references(parsed)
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
        return SyncDiagramToModelResult.of(
            write_result, removed_entity_ids=dropped_entities, removed_connection_ids=dropped_connections,
            body_kept=keeps_body,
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
