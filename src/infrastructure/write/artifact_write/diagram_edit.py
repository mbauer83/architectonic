"""Diagram editing operations."""

from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.candidate_repository import CandidateRepository
from src.application.modeling.artifact_write import format_diagram_puml
from src.application.modeling.artifact_write_layout import ensure_puml_layout, rebuild_puml_layout
from src.application.repo_path_helpers import diagram_source_root, resolve_diagram_source_path
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.diagram_format_version import (
    FIRST_FORMAT_VERSION,
    newer_format_refusal,
    version_to_stamp,
)
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY
from src.domain.purpose_lines import read_purpose_lines

from ._diagram_edge_labels import merged_edge_labels
from ._diagram_group_move import _verification_to_dict, commit_diagram_write
from ._diagram_layout_write import identified_groupings, layout_for_write
from ._diagram_structure import refused_for_structure
from ._workspace_id_refusal import refused_for_workspace_ids
from .boundary import modification_stamp
from .coerce import as_optional_str_list
from .diagram_body_preparation import (
    _prepare_diagram_puml_body,
    _restate_generated_declarations,
    _with_instances_restated,
    icons_for,
    with_icons_prepared,
)
from .diagram_references import (
    _collect_diagram_renderer_references,
    _infer_reference_ids_from_puml,
    _merge_reference_ids,
    _prune_unknown_references,
    diagram_entities_are_authoritative,
    full_entity_spellings,
    reconcile_recorded_connections,
)
from .diagram_render import _render_diagram_entities_puml
from .diagram_render_input import render_entities_restored
from .enterprise_edit_arguments import EDGE_LABELS_UNSET, KEYWORDS_UNSET, VIEWPOINT_UNSET, Interception, diagram_change
from .parse_existing import parse_diagram_file
from .types import WriteResult

if TYPE_CHECKING:
    from src.application.artifacts.query import ArtifactRepository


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
) -> WriteResult:
    """Edit an existing diagram file.

    If ``puml`` is provided, replaces the PUML body and re-runs auto-layout.
    Other fields (name, keywords, version, status) update frontmatter only.
    ``group`` re-homes the diagram to a different diagram-collection slug
    (moving the source file and its rendered outputs); omit to leave it in
    place. Always re-verifies and re-renders PNG on successful write.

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
    from src.application.modeling.binding_normalize import (
        bindings_of_drawn_elements,
        normalize_bindings,
        strip_diagram_shorthand,
    )
    from src.domain.diagrams.bindings import bindings_to_raw
    assert_write_root(repo_root)

    if (recorded := diagram_change(
        into=Interception(verifier.registry, verifier, clear_repo_caches, repo, repo_root, artifact_id, dry_run),
        puml=puml, name=name, keywords=keywords, diagram_entities=diagram_entities, viewpoint=viewpoint,
        stakeholders=stakeholders, concerns=concerns,
        diagram_connections=diagram_connections, entity_ids_used=entity_ids_used, bindings=bindings,
        connection_ids_used=connection_ids_used, view_derivations=view_derivations, tlp=tlp, group=group,
        version=version, status=status, edge_labels=edge_labels, authored_groupings=authored_groupings,
        manual_layout=manual_layout, layout=layout,
    )) is not None:
        return recorded

    warnings: list[str] = []

    _find = verifier.registry.find_file_by_id if verifier.registry is not None else None
    diagram_path = resolve_diagram_source_path(repo_root, artifact_id, _find)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found under {diagram_source_root(repo_root)}")

    parsed = parse_diagram_file(diagram_path)
    fm = parsed.frontmatter
    # A caller-supplied short/stale-slug id resolved to diagram_path above; canonicalize to
    # the file's own recorded id now so nothing downstream (frontmatter, group-move filename,
    # WriteResult) writes the short form back out as if it were the real artifact id.
    artifact_id = str(fm.get("artifact-id", artifact_id))

    eff_name = name if name is not None else str(fm.get("name", ""))
    eff_version = version if version is not None else str(fm.get("version", "0.1.0"))
    eff_status = status if status is not None else str(fm.get("status", "draft"))
    _fm_tlp = fm.get("tlp")
    eff_tlp = tlp if tlp is not None else (str(_fm_tlp) if isinstance(_fm_tlp, str) else None)
    eff_keywords = keywords if keywords is not KEYWORDS_UNSET else as_optional_str_list(fm.get("keywords"))
    eff_diagram_entities = (
        with_icons_prepared(diagram_entities) if diagram_entities is not None else fm.get("diagram-entities")
    )
    eff_diagram_connections = diagram_connections if diagram_connections is not None else fm.get("connections")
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
    if diagram_entities is not None:
        from src.application.identifier_allocator import get_default_allocator  # noqa: PLC0415
        from src.infrastructure.write.artifact_write.diagram_entity_identity import (  # noqa: PLC0415
            normalize_diagram_entity_identities,
        )
        diagram_entities, diagram_connections, bindings = normalize_diagram_entity_identities(  # type: ignore[assignment]
            diagram_type,
            diagram_entities,  # type: ignore[arg-type]
            list(diagram_connections or []),
            list(bindings or []),
            module_catalog=verifier.runtime_catalogs.diagram_types,
            allocator=get_default_allocator(),
        )
    eff_manual_layout = manual_layout if manual_layout is not None else fm.get("manual-layout") is True
    _raw_ag = fm.get("authored-groupings")
    _existing_ag = [g for g in _raw_ag if isinstance(g, dict)] if isinstance(_raw_ag, list) else []
    stated_groupings = identified_groupings(authored_groupings, diagram_id=artifact_id, stored=_existing_ag)
    eff_authored_groupings = stated_groupings if stated_groupings is not None else _existing_ag
    # A caller may name an entity by its short id; recorded beside the full id the body's inference
    # finds, it was listed twice (B83). Normalised here, where the caller's statement enters.
    eff_entity_ids_used = full_entity_spellings(entity_ids_used, verifier.registry)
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
    _raw_vd = fm.get("view_derivations")
    existing_vd = [v for v in _raw_vd if isinstance(v, dict)] if isinstance(_raw_vd, list) else []
    eff_view_derivations: list[dict[str, object]] | None = (
        view_derivations if view_derivations is not None else (existing_vd or None)
    )

    # Bindings: existing from file + new from caller, then normalize shorthand from entities
    _raw_b = fm.get("bindings")
    existing_raw_bindings = [b for b in _raw_b if isinstance(b, dict)] if isinstance(_raw_b, list) else []
    if diagram_entities is not None:
        # The caller replaced the elements: a stored binding of one it took away goes with it.
        existing_raw_bindings = bindings_of_drawn_elements(existing_raw_bindings, eff_diagram_entities)
    merged_raw_bindings = list(bindings or []) if replace_bindings else existing_raw_bindings + list(bindings or [])
    norm_bindings = normalize_bindings(
        eff_diagram_entities if isinstance(eff_diagram_entities, dict) else None,
        merged_raw_bindings,
    )
    clean_entities = strip_diagram_shorthand(
        eff_diagram_entities if isinstance(eff_diagram_entities, dict) else None
    )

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
        connections=eff_diagram_connections, bindings=bindings_to_raw(norm_bindings), path=diagram_path,
        artifact_id=artifact_id, warnings=warnings,
    )) is not None:
        return refusal

    # E334 reference-impact: detect removed classifiers still referenced by other diagrams.
    if committed_repo is not None and diagram_entities is not None and isinstance(clean_entities, dict):
        from src.application.candidate_repository import candidate_with  # noqa: PLC0415
        from src.application.verification._verifier_contribution_runner import (  # noqa: PLC0415
            held_record_scopes_from_catalogs,
            run_repository_contributions,
        )
        from src.domain.ontology_representation.artifact_types import DiagramRecord  # noqa: PLC0415
        _new_diag = DiagramRecord(
            artifact_id=artifact_id, artifact_type="diagram",
            name=eff_name, version=eff_version, status=eff_status,
            diagram_type=diagram_type, path=diagram_path,
            extra={"diagram-entities": clean_entities},
        )
        _catalogs = getattr(verifier, "_catalogs", None)
        _scopes = held_record_scopes_from_catalogs(_catalogs) if _catalogs is not None else {}
        _cand = candidate_with(committed_repo, changed_diagrams=[_new_diag], record_scopes=_scopes)
        _rr = run_repository_contributions(
            candidate=_cand, committed=committed_repo, runtime_catalogs=_catalogs, repo_path=repo_root,
        )
        if _rr is not None and not _rr.valid:
            return WriteResult(
                wrote=False, path=diagram_path, artifact_id=artifact_id,
                content=None, warnings=warnings,
                verification=_verification_to_dict(diagram_path, _rr),
            )

    norm_bindings_raw = bindings_to_raw(norm_bindings)

    # Edge-label overrides: the caller's delta merged into the stored map, each keyed by its drawn relation.
    eff_edge_labels = merged_edge_labels(
        fm.get("edge-labels"), None if edge_labels is EDGE_LABELS_UNSET else edge_labels
    )

    # Determine PUML body; the scope the persist path stripped is restored from the scoped-by
    # binding so the C4 renderer uses model-backed mode.
    body_drawn_connection_ids: list[str] | None = None
    body_drawn_entity_ids: list[str] | None = None
    undecided_pairs: frozenset[frozenset[str]] = frozenset()
    if (
        eff_diagram_entities is not None
        and isinstance(eff_diagram_entities, dict)
        and puml is None
        and diagram_entities_are_authoritative(verifier, diagram_type)
    ):
        render_entities = render_entities_restored(dict(eff_diagram_entities), norm_bindings, eff_view_derivations)
        eff_diagram_conns = eff_diagram_connections if isinstance(eff_diagram_connections, list) else None
        puml_body = _render_diagram_entities_puml(
            diagram_type, eff_name, render_entities, eff_diagram_conns, repo_root,
            edge_labels=eff_edge_labels, icon_source=icons_for(verifier, render_entities),
        )
        collected_entity_ids, collected_connection_ids = _collect_diagram_renderer_references(
            diagram_type,
            repo_root,
            render_entities,
            eff_diagram_conns,
            bindings=norm_bindings_raw,
        )
        eff_entity_ids_used = _merge_reference_ids(eff_entity_ids_used, collected_entity_ids)
        # The renderer reports what it drew, so there is nothing it was unsure about.
        body_drawn_connection_ids = collected_connection_ids
        body_drawn_entity_ids = collected_entity_ids
    elif puml is not None:
        # Untrusted input: reject file/network preprocessor directives before the body is
        # prepared, rendered (verification renders it), or stored — a submitted
        # `!include /etc/passwd` would otherwise exfiltrate a server file into the SVG.
        from src.infrastructure.rendering.puml_safety import assert_user_puml_safe  # noqa: PLC0415

        assert_user_puml_safe(puml)
        puml_body = puml.strip("\n") + "\n"
        puml_body = _prepare_diagram_puml_body(puml_body, repo_root, diagram_type)
        # Both are idempotent and both skip when [hidden] links are already present, so
        # user-provided explicit hidden chains are preserved either way.
        puml_body = rebuild_puml_layout(puml_body) if rebuild_layout else ensure_puml_layout(puml_body)
        inferred_entity_ids, inferred_connection_ids, undecided_pairs = _infer_reference_ids_from_puml(
            repo_root, puml_body
        )
        eff_entity_ids_used = _merge_reference_ids(eff_entity_ids_used, inferred_entity_ids)
        body_drawn_connection_ids = inferred_connection_ids
        body_drawn_entity_ids = inferred_entity_ids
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
    if body_drawn_connection_ids is not None or body_drawn_entity_ids is not None:
        eff_connection_ids_used = reconcile_recorded_connections(
            caller_supplied=connection_ids_used,
            stored=stored_connection_ids_used,
            drawn=body_drawn_connection_ids,
            drawn_entity_ids=body_drawn_entity_ids,
            undecided_pairs=undecided_pairs,
        )

    # Drop references to entities/connections that no longer exist (e.g. after a rename or
    # delete) so a stale cached reference cannot leave the diagram permanently unwritable.
    eff_entity_ids_used, eff_connection_ids_used = _prune_unknown_references(
        verifier.registry, eff_entity_ids_used, eff_connection_ids_used
    )

    from src.domain.viewpoints.viewpoint_application_parsing import normalize_viewpoint_frontmatter

    eff_viewpoint_raw = fm.get("viewpoint") if viewpoint is VIEWPOINT_UNSET else viewpoint
    eff_viewpoint = normalize_viewpoint_frontmatter(eff_viewpoint_raw, target_kind="diagram", target_id=artifact_id)
    if viewpoint is not VIEWPOINT_UNSET:
        # New applications only — an already-persisted value is a verifier concern.
        from src.infrastructure.write.artifact_write.diagram import (  # noqa: PLC0415
            _refuse_signal_viewpoint_persistence,
        )

        _refuse_signal_viewpoint_persistence(eff_viewpoint, verifier)

    eff_diagram_conns_raw = eff_diagram_connections if isinstance(eff_diagram_connections, list) else None
    eff_layout = layout_for_write(
        stated=layout, stored=fm.get(LAYOUT_KEY), manual_layout=eff_manual_layout, verifier=verifier,
        diagram_type=diagram_type, warnings=warnings, entity_ids_used=eff_entity_ids_used,
        connection_ids_used=eff_connection_ids_used, diagram_entities=clean_entities,
        diagram_connections=eff_diagram_conns_raw, authored_groupings=eff_authored_groupings,
        bindings=norm_bindings_raw,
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
        bindings=bindings_to_raw(norm_bindings) if norm_bindings else None,
        edge_labels=eff_edge_labels or None,
        puml_body=puml_body,
        tlp=eff_tlp,
        viewpoint=eff_viewpoint,
        purpose_lines=eff_purpose_lines,
        diagram_format_version=eff_format_version,
        authored_groupings=eff_authored_groupings or None,
        manual_layout=eff_manual_layout,
        layout=eff_layout,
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


def is_a_table(verifier: ArtifactVerifier, diagram_type: str) -> bool:
    """Whether `diagram_type` is a table its own module edits, rather than a picture."""
    module = verifier.runtime_catalogs.diagram_types.find_diagram_type(diagram_type)
    return module is not None and module.body_is_a_table
