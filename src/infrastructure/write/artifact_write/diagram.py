import re
from collections.abc import Callable
from pathlib import Path

from src.application.derivation.refresher_reach import refuse_a_derivation_naming_what_the_writer_does_not_read
from src.application.derivation.stored_parameters import derivations_as_stored
from src.application.modeling.artifact_write import (
    DiagramConnectionInferenceMode,
    format_diagram_puml,
    generate_diagram_id,
)
from src.application.repo_path_helpers import diagram_source_confidential_root, diagram_source_root
from src.application.repository_confinement import group_segments, path_inside
from src.application.verification._issue_serialization import as_issue_dict
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_types import ENTITY_ID_RE, Issue, Severity
from src.domain.diagrams.diagram_format_version import version_to_stamp
from src.domain.diagrams.rendering_options import options_as_stored
from src.domain.purpose_lines import PurposeLines
from src.domain.repository.groups import UNCATEGORIZED
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file
from src.infrastructure.write.artifact_write.single_write import (
    as_the_writer_reads,
    published_through_a_transaction,
    verified_as_the_writer_reads,
)

from ._artifact_deduplication import extract_friendly_slug, repository_apart_from_this_write, validate_diagram_unique
from ._diagram_layout_write import identified_groupings, layout_for_write
from ._diagram_structure import refused_for_structure, with_starting_content
from ._empty_boxes import drawn_as, without_empty_boxes
from ._workspace_id_refusal import refused_for_workspace_ids
from .boundary import assert_engagement_write_root
from .diagram_body_drawing import DiagramElements, body_drawn_from_elements, body_from_supplied_puml
from .diagram_body_preparation import _with_instances_restated
from .diagram_confidentiality import ensure_confidential_gitignore, is_confidential_diagram_source
from .diagram_elements import bound_elements, identified_elements
from .diagram_references import _merge_reference_ids
from .diagram_render import render_diagram_outputs
from .diagram_type_facts import declared_rendering_options, written_format_version
from .diagram_viewpoint_application import applied_viewpoint
from .types import WriteResult
from .verify import verify_content_in_temp_path


def _verification_to_dict(path: Path, res) -> dict[str, object]:
    return {
        "path": str(path),
        "file_type": "diagram",
        "valid": res.valid,
        "issues": [as_issue_dict(i) for i in res.issues],
    }


def _id_stated_by(puml: str) -> str | None:
    """The `@startuml` token of a supplied body, where it is itself a canonical id.

    Round-tripping a generated diagram keeps its id; a bare label must not leak into one (→ W041).
    """
    m = re.search(r"@startuml\s+(\S+)", puml)
    return m.group(1).strip() if m and ENTITY_ID_RE.match(m.group(1).strip()) else None


@published_through_a_transaction
def create_diagram(
    *,
    repo_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    diagram_type: str,
    name: str,
    puml: str,
    artifact_id: str | None,
    keywords: list[str] | None = None,
    diagram_entities: dict[str, object] | None = None,
    diagram_connections: list[dict[str, object]] | None = None,
    entity_ids_used: list[str] | None = None,
    connection_ids_used: list[str] | None = None,
    view_derivations: list[dict[str, object]] | None = None,
    bindings: list[dict[str, object]] | None = None,
    authored_groupings: list[dict[str, object]] | None = None,
    layout: dict[str, object] | None = None,
    rendering_options: dict[str, str] | None = None,
    version: str,
    status: str,
    last_updated: str | None,
    tlp: str | None = None,
    viewpoint: dict[str, object] | None = None,
    stakeholders: list[object] | None = None,
    concerns: list[object] | None = None,
    connection_inference: DiagramConnectionInferenceMode = "none",
    auto_include_stereotypes: bool = True,
    dry_run: bool,
    group: str = UNCATEGORIZED,
) -> WriteResult:
    assert_engagement_write_root(repo_root)
    verifier = verified_as_the_writer_reads(verifier)

    from .boundary import modification_stamp

    stored_derivations = derivations_as_stored(view_derivations, verifier.runtime_catalogs.derivation)
    view_derivations = stored_derivations.derivations
    if (seen := as_the_writer_reads(verifier.registry)) is not None:
        refuse_a_derivation_naming_what_the_writer_does_not_read(view_derivations, seen=seen)
    warnings: list[str] = list(stored_derivations.warnings)
    last = last_updated or modification_stamp()
    purpose_lines = PurposeLines().restated(stakeholders=stakeholders, concerns=concerns)
    chosen_options = options_as_stored(declared_rendering_options(verifier, diagram_type), {}, rendering_options)
    if not puml:
        diagram_entities = with_starting_content(verifier, diagram_type, diagram_entities, diagram_connections)
    if diagram_entities is not None:
        stated = identified_elements(
            diagram_type=diagram_type, entities=diagram_entities, connections=list(diagram_connections or []),
            bindings=list(bindings or []), catalog=verifier.runtime_catalogs.diagram_types, stored_frontmatter=None,
        )
        diagram_entities, diagram_connections, bindings = stated.entities, stated.connections, stated.bindings
    bound = bound_elements(diagram_entities, bindings)
    clean_entities = bound.entities

    # Workspace-id format check: all workspace entity ids in a new diagram are new.
    _named = artifact_id or "new-diagram"
    if diagram_entities is not None and (refusal := refused_for_workspace_ids(
        verifier=verifier, diagram_type=diagram_type, entities=clean_entities, stored_frontmatter=None,
        path=repo_root / "diagram-catalog" / "diagrams" / f"{_named}.puml", artifact_id=_named,
        verified_as=f"{_named}.puml", issue_location=_named, warnings=warnings,
    )) is not None:
        return refusal
    if diagram_entities is not None and (refusal := refused_for_structure(
        verifier=verifier, diagram_type=diagram_type, stored_frontmatter=None, entities=clean_entities,
        connections=diagram_connections, bindings=bound.raw_bindings, path=repo_root / f"{_named}.puml",
        artifact_id=_named, warnings=warnings,
    )) is not None:
        return refusal

    if diagram_entities is not None and not puml:
        elements = DiagramElements(
            entities=diagram_entities, connections=diagram_connections, bindings=bound.bindings,
            view_derivations=view_derivations, rendering_options=chosen_options,
        )
        drawn = body_drawn_from_elements(
            elements, diagram_type=diagram_type, name=name, repo_root=repo_root, verifier=verifier,
        )
        effective_id = artifact_id or generate_diagram_id(diagram_type, name)
    else:
        drawn = body_from_supplied_puml(
            puml, diagram_type=diagram_type, repo_root=repo_root, include_stereotypes=auto_include_stereotypes,
        )
        stated_id = artifact_id if artifact_id is not None else _id_stated_by(puml)
        effective_id = stated_id or generate_diagram_id(diagram_type, name)
    # A fresh artifact has no stored value to carry, so merging the caller's own argument with what the
    # body draws is right here and the reconcile an edit needs is not. What inference could not decide is
    # likewise nothing to salvage.
    entity_ids_used = _merge_reference_ids(entity_ids_used, drawn.entity_ids)
    connection_ids_used = _merge_reference_ids(connection_ids_used, drawn.connection_ids)
    # What the diagram states about its instances — labels, icons — reaches a body the surfaces
    # generated before this write through the same step an edit uses; on a body rendered here it is a
    # no-op, and a notation without the capability is left alone.
    puml_body = _with_instances_restated(drawn.puml_body, clean_entities, diagram_type, verifier, entity_ids_used)

    viewpoint_fm = applied_viewpoint(viewpoint, artifact_id=effective_id, verifier=verifier)

    authored_groupings = identified_groupings(authored_groupings, diagram_id=effective_id)
    if authored_groupings is not None:  # a saved diagram holds no empty box
        authored_groupings, layout = without_empty_boxes(
            authored_groupings, drawn_as(entity_ids_used, clean_entities, bound.raw_bindings), verifier=verifier,
            layout=layout, warnings=warnings)
    stated_layout = layout_for_write(
        artifact_id=effective_id, stated=layout, stored=None, manual_layout=False,
        verifier=verifier, diagram_type=diagram_type,
        warnings=warnings, entity_ids_used=entity_ids_used, connection_ids_used=connection_ids_used,
        diagram_entities=clean_entities, diagram_connections=diagram_connections,
        authored_groupings=authored_groupings, bindings=bound.raw_bindings,
    )
    content = format_diagram_puml(
        artifact_id=effective_id,
        diagram_type=diagram_type,
        name=name,
        version=version,
        status=status,
        last_updated=last,
        keywords=keywords,
        diagram_entities=clean_entities,
        diagram_connections=diagram_connections,
        entity_ids_used=entity_ids_used,
        connection_ids_used=connection_ids_used,
        view_derivations=view_derivations,
        bindings=bound.stored_bindings,
        authored_groupings=authored_groupings,
        layout=stated_layout,
        puml_body=puml_body,
        tlp=tlp,
        viewpoint=viewpoint_fm,
        purpose_lines=purpose_lines,
        diagram_format_version=version_to_stamp(written_format_version(verifier, diagram_type)),
        rendering_options=chosen_options,
    )

    # Confidential assurance diagrams are redirected to a gitignored source root so their
    # source never reaches the shared catalog (mirrors G-f for the rendered output).
    if is_confidential_diagram_source(diagram_type, tlp):
        diag_src_root = diagram_source_confidential_root(repo_root)
        if not dry_run:
            ensure_confidential_gitignore(diag_src_root)
    else:
        diag_src_root = diagram_source_root(repo_root)
    path = path_inside(repo_root, diag_src_root, *group_segments(group), f"{effective_id}.puml")

    friendly_slug = extract_friendly_slug(effective_id)
    repo = repository_apart_from_this_write(repo_root)
    try:
        validate_diagram_unique(repo, diagram_type, friendly_slug)
    except ValueError as e:
        # Report validation error in preview/dry_run
        error_msg = str(e)
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=effective_id,
            content=None,
            warnings=[error_msg],
            verification={
                "valid": False,
                "issues": [
                    {
                        "severity": "error",
                        "code": "duplicate_artifact",
                        "message": error_msg,
                        "location": None,
                    }
                ],
            },
        )

    if dry_run:
        res = verify_content_in_temp_path(
            verifier=verifier,
            file_type="diagram",
            desired_name=path.name,
            content=content,
            support_repo_root=repo_root,
        )
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=effective_id,
            content=content,
            warnings=warnings,
            verification=_verification_to_dict(path, res),
        )

    path.parent.mkdir(parents=True, exist_ok=True)
    prev = path.read_text(encoding="utf-8") if path.exists() else None
    write_file(path, content)

    res = verifier.verify_diagram_file(path)
    if not res.valid:
        if prev is None:
            try:
                remove_file(path)
            except OSError:
                pass
        else:
            write_file(path, prev)
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=effective_id,
            content=content,
            warnings=warnings,
            verification=_verification_to_dict(path, res),
        )

    # Render PNG + SVG after successful write. A failure here is reported as an *issue*, not only
    # as a warning: the file was written and is valid, but its picture is the artifact people
    # actually look at, and a layout crash used to come back as `verification.valid: true` with a
    # Java stack trace buried in `warnings`. A caller — or a CI step — could not tell a rendered
    # diagram from one that wrote a stack trace to disk.
    render_failures = render_diagram_outputs(path, warnings)
    res.issues.extend(
        # E350 is the existing "PlantUML error" code the syntax verifier already emits; a layout
        # crash is the same class of fact, so it reuses it rather than minting a second vocabulary.
        Issue(Severity.ERROR, "E350", failure, str(path))
        for failure in render_failures
    )

    clear_repo_caches(path)

    return WriteResult(
        wrote=True,
        path=path,
        artifact_id=effective_id,
        content=None,
        warnings=warnings,
        verification=_verification_to_dict(path, res),
    )
