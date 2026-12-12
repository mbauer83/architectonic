"""MCP write tools: entity creation and catalog help."""

from typing import Annotated

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]
from pydantic import Field

from src.application.modeling.relationship_check import relationship_checks
from src.application.response_contract import Detail
from src.application.verification._issue_serialization import diagnostic_texts, said_if_any
from src.infrastructure.advice_wire import AcceptedAdviceEntry, acknowledgements
from src.infrastructure.app_bootstrap import process_runtime_catalogs
from src.infrastructure.mcp.artifact_mcp.guidance_answers import pair_alone, stated_once
from src.infrastructure.mcp.artifact_mcp.write._common import (
    _out,
    artifact_write_ops,
    authoritative_callbacks_for,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.tool_annotations import LOCAL_WRITE, READ_ONLY
from src.infrastructure.relationship_check_wire import RELATIONSHIPS_PER_CHECK, CheckedRelationship, asked


def artifact_help() -> dict[str, object]:
    return artifact_write_ops.write_help()


def artifact_authoring_guidance(
    filter: list[str] | None = None,  # noqa: A002
    diagram_type: str | None = None,
    target: str | None = None,
    detail: Detail = "summary",
    check: Annotated[
        list[CheckedRelationship] | None,
        Field(
            max_length=RELATIONSHIPS_PER_CHECK,
            description="Relationships to check, each by its types; answered alone, one standing each.",
        ),
    ] = None,
) -> dict[str, object]:
    from src.infrastructure.mcp.artifact_mcp.context import resolve_repo_root  # noqa: PLC0415

    catalogs = process_runtime_catalogs()
    if check is not None:
        return {"relationships": relationship_checks(
            catalogs.connections, catalogs.ontology.all_entity_type_names(),
            catalogs.ontology.all_connection_type_names(), asked(check),
        )}
    guidance = artifact_write_ops.get_type_guidance(
        filter=filter,
        diagram_type=diagram_type,
        target=target,
        catalogs=catalogs,
        # REST/MCP parity: the connection metadata schemata are per-repo files, so both
        # transports must resolve a root or neither can carry them.
        repo_root=resolve_repo_root(repo_root=None, repo_preset=None),
    )
    if target is not None and diagram_type is None and detail == "summary":
        return pair_alone(guidance)
    return stated_once(guidance)


def artifact_create_entity(
    *,
    artifact_type: str,
    name: str,
    summary: str | None = None,
    properties: dict[str, object] | None = None,
    attribute_types: dict[str, str] | None = None,
    notes: str | None = None,
    keywords: list[str] | None = None,
    specializations: list[str] | None = None,
    accepted_advice: list[AcceptedAdviceEntry] | None = None,
    artifact_id: str | None = None,
    version: str = "0.1.0",
    status: str = "draft",
    group: str | None = None,
    from_diagram_element: dict[str, object] | None = None,
    dry_run: bool = True,
    repo_root: str | None = None,
) -> dict[str, object]:
    roots = resolve_repo_roots(
        repo_scope="engagement",
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=None,
    )
    mutation_context, clear_repo_caches = authoritative_callbacks_for(roots)
    root = roots[0]

    if from_diagram_element:
        from src.infrastructure.write.artifact_write.materialization import (  # noqa: PLC0415
            DiagramElementRef,
            materialize_entity,
        )
        ref = DiagramElementRef(
            diagram_id=str(from_diagram_element.get("diagram_id", "")),
            diagram_element_id=str(from_diagram_element.get("diagram_element_id", "")),
            diagram_element_kind=str(from_diagram_element.get("diagram_element_kind", "entity")),
            correspondence_kind_after=str(from_diagram_element.get("correspondence_kind_after", "represents")),
        )
        mat = materialize_entity(
            repo_root=root,
            verifier=verifier_for(roots_key(roots), include_registry=False),
            clear_repo_caches=clear_repo_caches,
            ref=ref, artifact_type=artifact_type, name=name,
            summary=summary, properties=properties, attribute_types=attribute_types, notes=notes, keywords=keywords,
            version=version, status=status, dry_run=dry_run,
        )
        if mat.wrote and not dry_run:
            mutation_context.finalize()
        return {
            "dry_run": dry_run,
            "wrote": mat.wrote,
            "entity_id": mat.entity_id,
            "proposed_entity_id": mat.proposed_entity_id,
            "diagram_id": mat.diagram_id,
            "diagram_element_id": mat.diagram_element_id,
            "binding": mat.binding or mat.proposed_binding,
            "proposed_content": mat.proposed_content,
            "verification": mat.verification,
            "warnings": diagnostic_texts(mat.warnings, roots),
            "error": said_if_any(mat.error, roots),
        }

    from src.domain.repository.groups import UNCATEGORIZED  # noqa: PLC0415

    result = artifact_write_ops.create_entity(
        repo_root=root,
        verifier=verifier_for(roots_key(roots), include_registry=False),
        clear_repo_caches=clear_repo_caches,
        artifact_type=artifact_type,
        name=name,
        summary=summary,
        properties=properties,
        attribute_types=attribute_types,
        notes=notes,
        keywords=keywords,
        specializations=specializations,
        accepted_advice=acknowledgements(accepted_advice),
        artifact_id=artifact_id,
        version=version,
        status=status,
        last_updated=None,
        dry_run=dry_run,
        group=group or UNCATEGORIZED,
    )
    if result.wrote and not dry_run:
        mutation_context.finalize()
    return _out(result, roots=roots, dry_run=dry_run)


def register_guidance(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_help",
        title="Artifact: Type Catalog",
        description=(
            "Return the full catalog of artifact types, entity types (by domain), connection types "
            "(by language), diagram types (with accepted domains), and the entity types a diagram's or "
            "viewpoint's stakeholders / concerns may reference. "
            "Call this first to discover valid type names — guessing them causes validation errors. "
            "For detailed authoring guidance call artifact_authoring_guidance."
        ),
        annotations=READ_ONLY,
        structured_output=False,
    )(artifact_help)

    mcp.tool(
        name="artifact_authoring_guidance",
        title="Artifact: Authoring Guidance",
        description=(
            "Return authoring guidance before creating entities or diagrams. "
            "Three independent params (usable separately or together):\n"
            "• diagram_type (str): diagram type block — when_to_use, when_not_to_use, "
            "accepted_domains, own entity types, diagram_entities schema, optional puml_notes, and "
            "structure: every rule the type declares about a diagram's own content (kinds, what each "
            "lives in, bounds, ordering, deletion, arrangement) — what diagram.part.* commands in "
            "artifact_patch_diagram and artifact_replace_diagram are checked against.\n"
            "• filter (list[str]): entity type guidance — create_when, never_create_when, "
            "permitted_connections (when the filter names types; a domain answers which types it "
            "holds, and the matrix is read by naming one), specializations (available specialization slugs for that "
            "type, with their own guidance), and an optional context array: layered guidance "
            "context composed along the type's ancestry (e.g. its domain), broadest first — "
            "present only when such context has been imported. Pass type names (e.g. "
            "['requirement', 'goal']) or domain names (e.g. ['motivation', 'strategy']) — not "
            "mixed. The response also includes connection_types: per relationship type, its own "
            "create_when/never_create_when (which relationship to reach for, and what it is "
            "confused with) plus any declared specializations.\n"
            "• target (str): pair-legality — requires filter with exactly one concrete type name; "
            "answers pair_guidance {outgoing, incoming, symmetric, derivation} for the (source, target) pair "
            "(derivation: which relationship types hold directly and which are derived, each derived one "
            "with whether the model may store it). detail='full' adds the direct relationships each derived "
            "one follows from, and connection_types narrowed to the types the pair permits, each with its "
            "guidance — ask with filter alone for the source type's guidance.\n"
            "• check (list of {source_type, connection_type, target_type}): where each relationship stands, "
            "answered alone under `relationships`, in the order asked: `permitted` (direct), `derived-storable` "
            "(derived, and a model may store it), `derived` (derived and not stored: a diagram may draw it) or "
            "`refused`. A derived one names up to three `routes` (the direct relationships it follows from, "
            "and `more_routes` beyond them); one a model may not store names under `permitted` what it may "
            "store between the two types; a name that is no type is listed under `unknown`.\n"
            "Each connection type's metadata schema is stated once, in `metadata_schemata`, and named where "
            "it applies by `metadata_schema_key`.\n"
            "Omit all to get type_index: every authorable entity type (name, prefix, domain, "
            "classes) and the connection and diagram types by name — what to name in filter, "
            "target or diagram_type for its guidance.\n\n"
            "Datatype diagrams — attribute type contract: each attribute's 'type' field is either "
            "{kind: 'primitive', name: '<name>'} for built-in scalar types, or "
            "{kind: 'classifier', id: '<type_id>'} for a named classifier type. "
            "Call artifact_query_datatype_types to discover available type_ids.\n\n"
            "To discover viewpoints to apply (via artifact_create_diagram/artifact_edit_diagram's "
            "'viewpoint' parameter), use artifact_query_viewpoint(action='list') — this tool covers "
            "entity/connection/diagram-type authoring only."
        ),
        annotations=READ_ONLY,
        structured_output=False,
    )(artifact_authoring_guidance)


def register(mcp: MCPServer) -> None:
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool  # noqa: PLC0415

    register_guidance(mcp)
    register_mutation_tool(
        mcp,
        artifact_create_entity,
        name="artifact_create_entity",
        title="Artifact Write: Create Entity",
        description=(
            "Create a model entity file. Defaults to the engagement repo from arch-init workspace "
            "config (repo_root optional). dry_run=true validates without writing. "
            "group: model-project slug to place the entity in (default: 'uncategorized'). "
            "from_diagram_element: {diagram_id, diagram_element_id, diagram_element_kind='entity', "
            "correspondence_kind_after='represents'} — when provided, atomically creates the entity "
            "and attaches a binding to the diagram element (materialization)."
        ),
        annotations=LOCAL_WRITE,
        structured_output=True,
    )
