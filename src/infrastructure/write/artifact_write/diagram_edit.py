"""Diagram editing operations."""

from collections.abc import Callable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.candidate_repository import CandidateRepository
from src.application.derivation.refresher_reach import refuse_a_derivation_naming_what_the_writer_does_not_read
from src.application.derivation.stored_parameters import derivations_as_stored
from src.application.modeling.artifact_write import format_diagram_puml
from src.application.modeling.artifact_write_layout import ensure_puml_layout, rebuild_puml_layout
from src.application.repo_path_helpers import diagram_source_root
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.bindings import scope_entity_ids
from src.domain.diagrams.diagram_format_version import (
    FIRST_FORMAT_VERSION,
    newer_format_refusal,
    version_to_stamp,
)
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY
from src.domain.diagrams.rendering_options import RenderingOption, options_as_stored, stated_options
from src.domain.purpose_lines import read_purpose_lines
from src.domain.viewpoints.view_derivations import selected_ids
from src.infrastructure.write.artifact_write.named_diagram import diagram_a_write_names
from src.infrastructure.write.artifact_write.single_write import (
    as_the_writer_reads,
    published_through_a_transaction_unless,
)

from ._diagram_edge_labels import merged_edge_labels
from ._diagram_group_move import commit_diagram_write
from ._diagram_layout_write import identified_groupings, layout_for_write
from ._diagram_structure import refused_for_structure
from ._empty_boxes import drawn_as, without_empty_boxes
from ._workspace_id_refusal import refused_for_workspace_ids
from .boundary import modification_stamp
from .coerce import as_optional_str_list, mapping_entries
from .diagram_body_drawing import DiagramElements, DrawnBody, body_drawn_from_elements, body_from_supplied_puml
from .diagram_body_preparation import _restate_generated_declarations, _with_instances_restated
from .diagram_delete import find_diagram_file
from .diagram_elements import bound_elements, identified_elements
from .diagram_references import (
    _merge_reference_ids,
    _prune_unknown_references,
    diagram_entities_are_authoritative,
    full_entity_spellings,
    reconcile_recorded_connections,
)
from .diagram_viewpoint_application import applied_viewpoint
from .enterprise_edit_arguments import (
    EDGE_LABELS_UNSET,
    KEYWORDS_UNSET,
    VIEWPOINT_UNSET,
    Interception,
    diagram_change,
    recorded_as_a_change,
)
from .parse_existing import parse_diagram_file
from .types import WriteResult

if TYPE_CHECKING:
    from src.application.artifacts.query import ArtifactRepository


@published_through_a_transaction_unless(recorded_as_a_change)
def edit_diagram(
    *,
    assert_write_root: Callable[[Path], None],
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    puml: str | None = None,
    name: str | None = None,
    keywords: list[str] | None = KEYWORDS_UNSET,
    diagram_entities: dict[str, object] | None = None,
    diagram_connections: list[dict[str, object]] | None = None,
    entity_ids_used: list[str] | None = None,
    connection_ids_used: list[str] | None = None,
    view_derivations: list[dict[str, object]] | None = None,
    bindings: list[dict[str, object]] | None = None,
    replace_bindings: bool = False,
    version: str | None = None,
    status: str | None = None,
    tlp: str | None = None,
    viewpoint: dict[str, object] | None = VIEWPOINT_UNSET,  # type: ignore[assignment]
    stakeholders: list[object] | None = None,
    concerns: list[object] | None = None,
    edge_labels: dict[str, str | None] | None = EDGE_LABELS_UNSET,  # type: ignore[assignment]
    group: str | None = None,
    rebuild_layout: bool = False,
    dry_run: bool,
    committed_repo: CandidateRepository | None = None,
    authored_groupings: list[dict[str, object]] | None = None,
    manual_layout: bool | None = None,
    repo: "ArtifactRepository | None" = None,
    layout: dict[str, object] | None = None,
    rendering_options: dict[str, str] | None = None,
) -> WriteResult:
    """Edit an existing diagram file.

    If ``puml`` is provided, replaces the PUML body and re-runs auto-layout.
    Other fields (name, keywords, version, status) update frontmatter only.
    ``group`` re-homes the diagram to a different diagram-collection slug
    (moving the source file and its rendered outputs); omit to leave it in
    place. Always re-verifies and re-renders PNG on successful write.

    ``rendering_options``: values for the rendering options the diagram's type offers, laid over the stored
    ones — omit to keep them. A value equal to the option's default is not stored. A body drawn from the
    diagram's elements is drawn with them; an ArchiMate body generated from the model is redrawn with them by
    the caller (`rendered_membership`); a body kept as written is not changed by them.

    ``layout``: the whole ``layout`` block to store — omit to keep the diagram's own, pass an empty
    mapping to remove it and return the diagram to PlantUML's arrangement with nothing else changed.

    ``viewpoint``: the ``ViewpointApplication`` frontmatter mapping (``{slug, version,
    enforcement_override?, derivation_params?}``) — omit to keep the diagram's existing
    application (if any) unchanged; pass a mapping to replace it; pass ``None`` explicitly
    to clear it (e.g. a GUI viewpoint selector set back to "none"). Validated and normalized
    through the same parse/serialize grammar the verifier reads back.

    ``stakeholders`` / ``concerns``: who the diagram is for and what it answers, each a list of prose
    entries and ``{ref: <id>}`` entries — omit to keep the stored list, pass ``[]`` to clear it (the
    diagram then shows its viewpoint's, if it applies one).

    Matrix diagrams (``diagram-type: matrix``) are markdown tables, not PUML:
    only name/keywords/version/status/tlp/group are supported (metadata + group
    move, table content preserved); ``puml``/``diagram_entities``/``viewpoint``/etc. raise
    ``ValueError`` — use ``create_matrix`` (the ``artifact_create_matrix`` MCP
    tool) with ``artifact_id`` set instead.
    """
    from src.application.modeling.binding_normalize import bindings_of_drawn_elements
    assert_write_root(repo_root)
    stored_derivations = derivations_as_stored(view_derivations, verifier.runtime_catalogs.derivation)
    view_derivations = stored_derivations.derivations

    if (recorded := diagram_change(
        into=Interception(verifier.registry, verifier, clear_repo_caches, repo, repo_root, artifact_id, dry_run),
        puml=puml, name=name, keywords=keywords, diagram_entities=diagram_entities, viewpoint=viewpoint,
        stakeholders=stakeholders, concerns=concerns,
        diagram_connections=diagram_connections, entity_ids_used=entity_ids_used, bindings=bindings,
        connection_ids_used=connection_ids_used, view_derivations=view_derivations, tlp=tlp, group=group,
        version=version, status=status, edge_labels=edge_labels, authored_groupings=authored_groupings,
        manual_layout=manual_layout, layout=layout, rendering_options=rendering_options,
    )) is not None:
        return replace(recorded, warnings=[*recorded.warnings, *stored_derivations.warnings])

    warnings: list[str] = list(stored_derivations.warnings)

    named_in = as_the_writer_reads(verifier.registry)  # what the edit names is looked up as its writer reads
    _find = named_in.find_file_by_id if named_in is not None else None
    # By its conventional place or the registry, else by listing the catalogue as the repository would:
    # in a stage a diagram nothing has touched is not at its place until it is listed.
    by_place_or_registry = diagram_a_write_names(repo_root, artifact_id, _find)
    diagram_path = by_place_or_registry or find_diagram_file(repo_root, artifact_id)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found under {diagram_source_root(repo_root)}")

    parsed = parse_diagram_file(diagram_path)
    fm = parsed.frontmatter
    # A caller-supplied short/stale-slug id resolved to diagram_path above; canonicalize to
    # the file's own recorded id now so nothing downstream (frontmatter, group-move filename,
    # WriteResult) writes the short form back out as if it were the real artifact id.
    artifact_id = str(fm.get("artifact-id", artifact_id))
    if view_derivations is not None and named_in is not None:
        refuse_a_derivation_naming_what_the_writer_does_not_read(
            view_derivations, seen=named_in, already=selected_ids(fm),
        )

    eff_name = name if name is not None else str(fm.get("name", ""))
    eff_version = version if version is not None else str(fm.get("version", "0.1.0"))
    eff_status = status if status is not None else str(fm.get("status", "draft"))
    _fm_tlp = fm.get("tlp")
    eff_tlp = tlp if tlp is not None else (str(_fm_tlp) if isinstance(_fm_tlp, str) else None)
    eff_keywords = keywords if keywords is not KEYWORDS_UNSET else as_optional_str_list(fm.get("keywords"))
    diagram_type = diagram_type_of(fm)
    if (newer := newer_format_refusal(fm, written_format_version(verifier, diagram_type), diagram_type)) is not None:
        raise ValueError(newer)
    eff_purpose_lines = read_purpose_lines(fm).restated(stakeholders=stakeholders, concerns=concerns)

    if is_a_table(verifier, diagram_type):
        from ._diagram_matrix_edit import edit_matrix_diagram  # noqa: PLC0415

        if layout is not None:
            raise ValueError("A matrix diagram is a table and takes no layout.")
        if stakeholders is not None or concerns is not None:
            raise ValueError("A matrix diagram takes no stakeholders or concerns; state them on a diagram.")

        return edit_matrix_diagram(
            repo_root=repo_root, verifier=verifier, clear_repo_caches=clear_repo_caches,
            diagram_path=diagram_path, artifact_id=artifact_id, name=name,
            keywords=None if keywords is KEYWORDS_UNSET else keywords,
            version=version, status=status, tlp=tlp, group=group, dry_run=dry_run,
            puml=puml, diagram_entities=diagram_entities, diagram_connections=diagram_connections,
            entity_ids_used=entity_ids_used, connection_ids_used=connection_ids_used,
            view_derivations=view_derivations, bindings=bindings, replace_bindings=replace_bindings,
            edge_labels_given=edge_labels is not EDGE_LABELS_UNSET,
            viewpoint=None if viewpoint is VIEWPOINT_UNSET else viewpoint,
        )

    eff_format_version = version_to_stamp(written_format_version(verifier, diagram_type))
    eff_rendering_options = options_as_stored(
        declared_rendering_options(verifier, diagram_type), stated_options(fm), rendering_options,
    )
    if diagram_entities is not None:
        # First, before anything that is stored is computed from the caller's elements: a new
        # workspace-scoped element's id is allocated here, and everything below reads the allocated one.
        stated = identified_elements(
            diagram_type=diagram_type, entities=diagram_entities, connections=diagram_connections,
            bindings=bindings, catalog=verifier.runtime_catalogs.diagram_types, stored_frontmatter=fm,
        )
        diagram_entities, diagram_connections, bindings = stated.entities, stated.connections, stated.bindings
    eff_diagram_entities = diagram_entities if diagram_entities is not None else fm.get("diagram-entities")
    eff_diagram_connections = diagram_connections if diagram_connections is not None else fm.get("connections")
    stored_manual_layout = fm.get("manual-layout") is True
    eff_manual_layout = stored_manual_layout if manual_layout is None else manual_layout
    _existing_ag = mapping_entries(fm.get("authored-groupings"))
    stated_groupings = identified_groupings(authored_groupings, diagram_id=artifact_id, stored=_existing_ag)
    eff_authored_groupings = stated_groupings if stated_groupings is not None else _existing_ag
    # A caller may name an entity by its short id; recorded beside the full id the body's inference
    # finds, it was listed twice (B83). Normalised here, where the caller's statement enters.
    stated_entity_ids_used = full_entity_spellings(entity_ids_used, named_in)
    eff_entity_ids_used = stated_entity_ids_used
    if eff_entity_ids_used is None:
        eff_entity_ids_used = as_optional_str_list(fm.get("entity-ids-used"))
    # Kept apart on purpose. Merging a caller's own argument with what a new body draws is right;
    # carrying the *stored* value across a body replacement is the defect — a connection the new body
    # stopped drawing kept its reference. The two were conflated here, one line above the merge that
    # then could not tell them apart.
    stored_connection_ids_used = as_optional_str_list(fm.get("connection-ids-used"))
    eff_connection_ids_used = (
        connection_ids_used if connection_ids_used is not None else stored_connection_ids_used
    )

    # view_derivations: caller replaces; keep existing from file if caller omits
    existing_vd = mapping_entries(fm.get("view_derivations"))
    eff_view_derivations: list[dict[str, object]] | None = (
        view_derivations if view_derivations is not None else (existing_vd or None)
    )

    # Bindings: existing from file + new from caller, then normalize shorthand from entities
    existing_raw_bindings = mapping_entries(fm.get("bindings"))
    if diagram_entities is not None:
        # The caller replaced the elements: a stored binding of one it took away goes with it.
        existing_raw_bindings = bindings_of_drawn_elements(existing_raw_bindings, eff_diagram_entities)
    merged_raw_bindings = list(bindings or []) if replace_bindings else existing_raw_bindings + list(bindings or [])
    bound = bound_elements(eff_diagram_entities, merged_raw_bindings)
    clean_entities = bound.entities

    # Workspace-id format check: validate any NEW workspace entity ids in this edit.
    if diagram_entities is not None and (refusal := refused_for_workspace_ids(
        verifier=verifier, diagram_type=diagram_type, entities=clean_entities, stored_frontmatter=fm,
        path=diagram_path, artifact_id=artifact_id, verified_as=str(diagram_path),
        issue_location=str(diagram_path), warnings=warnings,
    )) is not None:
        return refusal
    # Q3's delta rule: refused only for what this write breaks that the stored diagram did not.
    if (diagram_entities is not None or diagram_connections is not None) and (refusal := refused_for_structure(
        verifier=verifier, diagram_type=diagram_type, stored_frontmatter=fm, entities=clean_entities,
        connections=eff_diagram_connections, bindings=bound.raw_bindings, path=diagram_path,
        artifact_id=artifact_id, warnings=warnings,
    )) is not None:
        return refusal

    # E334 reference-impact: detect removed classifiers still referenced by other diagrams.
    if committed_repo is not None and diagram_entities is not None and isinstance(clean_entities, dict):
        from src.domain.ontology_representation.artifact_types import DiagramRecord  # noqa: PLC0415

        from ._reference_impact_refusal import refused_for_reference_impact  # noqa: PLC0415

        edited = DiagramRecord(
            artifact_id=artifact_id, artifact_type="diagram", name=eff_name, version=eff_version,
            status=eff_status, diagram_type=diagram_type, path=diagram_path, extra={"diagram-entities": clean_entities},
        )
        if (refusal := refused_for_reference_impact(
            edited, committed_repo=committed_repo, verifier=verifier, repo_root=repo_root, warnings=warnings,
        )) is not None:
            return refusal

    # Edge-label overrides: the caller's delta merged into the stored map, each keyed by its drawn relation.
    eff_edge_labels = merged_edge_labels(
        fm.get("edge-labels"), None if edge_labels is EDGE_LABELS_UNSET else edge_labels
    )

    # Determine PUML body: drawn from the elements, where they are the diagram's body; else the one supplied.
    drawn: DrawnBody | None = None
    # Only an edit that states something the picture is drawn from draws it again. Who a view is for,
    # what it answers, its status or its keywords are not drawn; redrawing for them re-derived a
    # scope-bound view from the model as it is now and changed what it drew (B144).
    states_the_drawing = any(value is not None for value in (
        diagram_entities, diagram_connections, bindings, view_derivations, authored_groupings, layout,
        manual_layout, name,
    )) or rebuild_layout or edge_labels is not EDGE_LABELS_UNSET or viewpoint is not VIEWPOINT_UNSET
    if (
        isinstance(eff_diagram_entities, dict)
        and puml is None
        and states_the_drawing
        and diagram_entities_are_authoritative(verifier, diagram_type)
    ):
        elements = DiagramElements(
            entities=eff_diagram_entities, bindings=bound.bindings, view_derivations=eff_view_derivations,
            connections=eff_diagram_connections if isinstance(eff_diagram_connections, list) else None,
            rendering_options=eff_rendering_options,
        )
        drawn = body_drawn_from_elements(
            elements, diagram_type=diagram_type, name=eff_name, repo_root=repo_root, verifier=verifier,
            edge_labels=eff_edge_labels,
        )
        if scope_entity_ids(bound.bindings):
            # A projection of a scope decides what the diagram draws, and so what it records: what was
            # stored is what an earlier projection drew. Carried, an entity the model has since moved
            # out of the scope stayed recorded on a picture that no longer drew it.
            eff_entity_ids_used, stored_connection_ids_used = stated_entity_ids_used, None
    elif puml is not None:
        drawn = body_from_supplied_puml(
            puml, diagram_type=diagram_type, repo_root=repo_root,
            arrange=rebuild_puml_layout if rebuild_layout else ensure_puml_layout,
        )
    if drawn is not None:
        puml_body = drawn.puml_body
        eff_entity_ids_used = _merge_reference_ids(eff_entity_ids_used, drawn.entity_ids)
    else:
        # No body supplied. A sync asked for the picture to be rebuilt, so its generated
        # ranking is recomputed; every other edit — a rename, a binding, a status change —
        # leaves the stored body exactly as the author last left it.
        puml_body = rebuild_puml_layout(parsed.puml_body) if rebuild_layout else parsed.puml_body
        # Except the generated declarations it inlines, which the author never wrote: a palette or
        # a line style is the ontology's, and a body that keeps its own copy had no way of hearing
        # about a change to one. The only route by which a manual-layout diagram hears at all.
        puml_body = _restate_generated_declarations(puml_body, repo_root, diagram_type)

    # What the *diagram* states about its instances (labels, icons) reaches a rendered body through the
    # renderer, and a body that arrived already written — supplied, or kept as laid out — only here.
    puml_body = _with_instances_restated(puml_body, eff_diagram_entities, diagram_type, verifier, eff_entity_ids_used)

    # One reconcile, above both ways a body arrives. They differ only in how the fresh reference set
    # was obtained — rendered from `diagram-entities`, or read off a supplied `puml` — and both end
    # by handing it to the same question, so the answer is stated once.
    if drawn is not None and (drawn.connection_ids is not None or drawn.entity_ids is not None):
        eff_connection_ids_used = reconcile_recorded_connections(
            caller_supplied=connection_ids_used,
            stored=stored_connection_ids_used,
            drawn=drawn.connection_ids,
            drawn_entity_ids=drawn.entity_ids,
            undecided_pairs=drawn.undecided_pairs,
        )

    # Drop references to entities/connections that no longer exist (e.g. after a rename or
    # delete) so a stale cached reference cannot leave the diagram permanently unwritable.
    eff_entity_ids_used, eff_connection_ids_used = _prune_unknown_references(
        named_in, eff_entity_ids_used, eff_connection_ids_used
    )

    from src.domain.viewpoints.viewpoint_application_parsing import normalize_viewpoint_frontmatter

    # A new application is refused where it must not be persisted; an already-persisted one is the verifier's.
    eff_viewpoint = (
        normalize_viewpoint_frontmatter(fm.get("viewpoint"), target_kind="diagram", target_id=artifact_id)
        if viewpoint is VIEWPOINT_UNSET
        else applied_viewpoint(viewpoint, artifact_id=artifact_id, verifier=verifier)
    )

    eff_diagram_conns_raw = eff_diagram_connections if isinstance(eff_diagram_connections, list) else None
    if stated_groupings is not None:  # a saved diagram holds no empty box; one stored before is the verifier's
        eff_authored_groupings, layout = without_empty_boxes(
            stated_groupings, drawn_as(eff_entity_ids_used, clean_entities, bound.raw_bindings), verifier=verifier,
            layout=layout, warnings=warnings)
    eff_layout = layout_for_write(
        artifact_id=artifact_id, stated=layout, stored=fm.get(LAYOUT_KEY), manual_layout=eff_manual_layout,
        verifier=verifier, diagram_type=diagram_type, warnings=warnings, entity_ids_used=eff_entity_ids_used,
        connection_ids_used=eff_connection_ids_used, diagram_entities=clean_entities,
        diagram_connections=eff_diagram_conns_raw, authored_groupings=eff_authored_groupings,
        bindings=bound.raw_bindings, stored_manual_layout=stored_manual_layout,
    )

    content = format_diagram_puml(
        artifact_id=artifact_id,
        diagram_type=diagram_type,
        name=eff_name,
        version=eff_version,
        status=eff_status,
        last_updated=modification_stamp(),
        keywords=eff_keywords,
        diagram_entities=clean_entities,
        diagram_connections=eff_diagram_conns_raw,
        entity_ids_used=eff_entity_ids_used,
        connection_ids_used=eff_connection_ids_used,
        view_derivations=eff_view_derivations,
        bindings=bound.stored_bindings,
        edge_labels=eff_edge_labels or None,
        puml_body=puml_body,
        tlp=eff_tlp,
        viewpoint=eff_viewpoint,
        purpose_lines=eff_purpose_lines,
        diagram_format_version=eff_format_version,
        authored_groupings=eff_authored_groupings or None,
        manual_layout=eff_manual_layout,
        layout=eff_layout,
        rendering_options=eff_rendering_options,
    )

    return commit_diagram_write(
        repo_root=repo_root,
        verifier=verifier,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        diagram_path=diagram_path,
        diagram_type=diagram_type,
        tlp=eff_tlp,
        group=group,
        content=content,
        warnings=warnings,
        dry_run=dry_run,
    )


def written_format_version(verifier: ArtifactVerifier, diagram_type: str) -> int:
    """The stored format version the running product writes for `diagram_type`."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module.diagram_format_version if module is not None else FIRST_FORMAT_VERSION


def declared_rendering_options(verifier: ArtifactVerifier, diagram_type: str) -> tuple[RenderingOption, ...]:
    """The rendering options `diagram_type` offers; none for a type the running product does not know."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module.rendering_options if module is not None else ()


def is_a_table(verifier: ArtifactVerifier, diagram_type: str) -> bool:
    """Whether `diagram_type` is a table its own module edits, rather than a picture."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module is not None and module.body_is_a_table
