"""Verification logic for diagram files — the PlantUML form and the matrix form.

The two share a spine (frontmatter, required fields, artifact type, status, scoped references,
viewpoint) and diverge only in what a body means: PlantUML has relation rules, structure and edge
labels; a matrix has a markdown table shape. Separated from the verifier facade for the same reason
documents and outgoing files already are — a facade should dispatch to rules, not hold them.

Their collaborators arrive as one context rather than seven parameters: a function needing seven
things from its caller is a function whose context has not been named.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal

from src.application.modeling.diagram_identities import StatedAlias, aliases_stated_in
from src.application.runtime_catalogs import RuntimeCatalogs
from src.application.verification._verifier_contribution_runner import run_diagram_contributions
from src.application.verification._verifier_rules_diagram_references import check_diagram_references_scoped
from src.application.verification._verifier_rules_drawings_held import check_drawings_are_of_entities_held
from src.application.verification._verifier_rules_edge_labels import check_edge_label_overrides
from src.application.verification._verifier_rules_generated_header import check_generated_header
from src.application.verification._verifier_rules_icons import check_icon_assignments
from src.application.verification._verifier_rules_layout import check_groupings_are_identified, check_layout
from src.application.verification._verifier_rules_own_boxes import check_boxes_hold_something
from src.application.verification._verifier_rules_puml_completeness import check_puml_relation_rules
from src.application.verification._verifier_rules_puml_declarations import check_puml_alias_declarations
from src.application.verification._verifier_rules_purpose_lines import check_purpose_lines
from src.application.verification._verifier_rules_rendering_options import check_rendering_options
from src.application.verification._verifier_rules_schema import check_frontmatter_schema
from src.application.verification._verifier_rules_viewpoint import check_viewpoint_for_diagram_type
from src.application.verification.artifact_verifier_parsing import (
    parse_frontmatter,
    parse_puml_frontmatter,
    read_file,
)
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.artifact_verifier_rules import (
    check_diagram_artifact_type,
    check_enum,
    check_internal_links,
    check_matrix_markdown_shape,
    check_puml_structure,
    check_required_fields,
)
from src.application.verification.artifact_verifier_types import (
    DIAGRAM_REQUIRED,
    VALID_STATUSES,
    Issue,
    Severity,
    VerificationResult,
)
from src.application.verification.purpose_line_references import PurposeLineResolution
from src.application.verification.verifier_ports import IconLibrary, PumlSyntaxPort
from src.application.viewpoints.registry_snapshot import RegistrySnapshot
from src.domain.diagrams.diagram_type_field import stated_diagram_type
from src.domain.diagrams.rendering_options import computed_box_kinds, stated_options

if TYPE_CHECKING:
    from src.application.verification._verifier_snapshot import RepositorySnapshot

RepoScope = Literal["enterprise", "engagement", "unknown"]

@dataclass(frozen=True)
class DiagramRuleContext:
    """What a diagram rule needs from the verifier that owns it."""

    registry: ArtifactRegistry | None
    catalogs: RuntimeCatalogs
    registry_snapshot: RegistrySnapshot
    candidate_repo: object
    puml_syntax: PumlSyntaxPort
    scope_for_path: Callable[[Path], RepoScope]
    repo_root_for_path: Callable[[Path], Path | None]
    icon_library: IconLibrary | None = None


def _check_common_header(fm: dict[str, Any], result: VerificationResult, loc: str) -> None:
    check_required_fields(fm, DIAGRAM_REQUIRED, result, loc)
    check_diagram_artifact_type(fm, result, loc)
    check_enum(fm, "status", VALID_STATUSES, result, loc)


def _check_scoped_references(
    ctx: DiagramRuleContext, fm: dict[str, Any], scope: RepoScope, result: VerificationResult, loc: str
) -> None:
    assert ctx.registry is not None
    check_diagram_references_scoped(
        fm,
        ctx.registry,
        scope,
        result,
        loc,
        diagram_type_catalog=ctx.catalogs.diagram_types,
        derivation_catalog=ctx.catalogs.derivation,
    )


def _check_layout(
    ctx: DiagramRuleContext, registry: ArtifactRegistry, fm: dict[str, Any], result: VerificationResult, loc: str
) -> None:
    """The layout rules, told the two things only the catalogs know: a type's domain, and who draws the body."""
    entity_types = ctx.catalogs.ontology.all_entity_types()
    module = ctx.catalogs.diagram_types.find_diagram_type(stated_diagram_type(fm))

    def domain_of_type(artifact_type: str) -> str:
        info = entity_types.get(artifact_type)
        return info.hierarchy[0] if info is not None and info.hierarchy else "common"

    check_layout(
        fm, registry, result, loc, domain_of_type=domain_of_type,
        holds_its_own_records=module is not None and module.body_is_rendered_from_diagram_entities
        and not module.arranges_on_canvas,
        computed=computed_box_kinds(module.rendering_options, stated_options(fm)) if module is not None
        else frozenset(),
    )
    check_boxes_hold_something(fm, registry, result, loc, domain_of_type=domain_of_type)
    if module is None or not module.body_is_rendered_from_diagram_entities:
        check_drawings_are_of_entities_held(fm, result, loc)


def _no_registry_issue(loc: str) -> Issue:
    return Issue(
        Severity.WARNING, "W002", "No ArtifactRegistry provided; entity/connection reference checks skipped", loc
    )


#: Every finding a diagram file can carry in either notation, as its rule modules spell them. Declared so
#: that what the verifier checks is a fact a reader can see; `test_each_verifier_declares_its_rule_codes`
#: holds it equal to the codes its modules emit.
RULE_CODES: frozenset[str] = frozenset({
    # A127 belongs to the outgoing verifier and is reached through the advice vocabulary the two share.
    "A127", "A341", "E001", "E011", "E012", "E013", "E014", "E021", "E022", "E031", "E042", "E043", "E045", "E101",
    "E102", "E104", "E180", "E185", "E186", "E187", "E301", "E302", "E303", "E304", "E305", "E306", "E307",
    "E308", "E309", "E310", "E311", "E312", "E313", "E314", "E315", "E316", "E317", "E318", "E319", "E320",
    "E335", "E340", "E364", "E365", "E370", "E371", "E372", "E373", "E374", "E401", "E402", "E403", "E404", "E405",
    "E406", "E407", "E408", "E409", "E410", "E411", "E412", "E413", "E414", "W002", "W031", "W041", "W042",
    "W043", "W051", "W052", "W053",
    "W044", "W046", "W155", "W156", "W160", "W180", "W181", "W182", "W183", "W303", "W304", "W305",
    "W306", "W307", "W321", "W322", "W361", "W362", "W375", "W376", "W377", "W378", "W379", "W387", "W388", "W390",
    # The structure a diagram type declares (`_structure_rules`): one block for every type, refusals
    # read as warnings over stored content, and the one module rule with a check of its own.
    "A450",
    "E430", "E431", "E432", "E433", "E434", "E435", "E436", "E437", "E438", "E439", "E440", "E441", "E442",
    "E443", "E444", "E445", "E446", "E447", "E448", "E449", "W430", "W431", "W432", "W433", "W434", "W435",
    "W436", "W437", "W438", "W439", "W440", "W441", "W442", "W443", "W444", "W445", "W446", "W447", "W448",
    "W449",
})


def verify_diagram(
    path: Path,
    ctx: DiagramRuleContext,
    *,
    run_syntax_check: bool,
    snapshot: RepositorySnapshot | None = None,
) -> VerificationResult:
    """Verify a PlantUML diagram file."""
    result = VerificationResult(path=path, file_type="diagram")
    loc = str(path)
    content = read_file(path, result, loc, snapshot=snapshot)
    if content is None:
        return result
    fm = parse_puml_frontmatter(content, result, loc)
    if fm is None:
        return result

    _check_common_header(fm, result, loc)
    scope = ctx.scope_for_path(path)
    repo_root = ctx.repo_root_for_path(path)
    if ctx.registry is not None:
        _check_scoped_references(ctx, fm, scope, result, loc)
        check_puml_relation_rules(
            content, fm, ctx.registry, scope, result, loc, runtime_catalogs=ctx.catalogs
        )
        module = check_viewpoint_for_diagram_type(
            fm,
            target_kind="diagram",
            runtime_catalogs=ctx.catalogs,
            registry=ctx.registry,
            registry_snapshot=ctx.registry_snapshot,
            result=result,
            loc=loc,
        )
        check_purpose_lines(
            fm, PurposeLineResolution(ctx.registry, ctx.catalogs.ontology.purpose_line_entity_types()), result, loc
        )
        check_icon_assignments(fm, ctx.registry, ctx.icon_library or ctx.registry, ctx.catalogs, result, loc)
        _check_layout(ctx, ctx.registry, fm, result, loc)
        if repo_root is not None:
            check_generated_header(module, content, repo_root, result, loc)
        if ctx.candidate_repo is not None and module is not None:
            run_diagram_contributions(
                module=module,
                candidate=ctx.candidate_repo,
                fm=fm,
                content=content,
                registry=ctx.registry,
                scope=scope,
                runtime_catalogs=ctx.catalogs,
                result=result,
                loc=loc,
            )
    else:
        result.issues.append(_no_registry_issue(loc))

    check_puml_structure(
        content, fm, result, loc, diagram_type_catalog=ctx.catalogs.diagram_types,
        display_alias_of=_display_alias_in(ctx.registry),
    )
    check_puml_alias_declarations(content, fm, result, loc, diagram_type_catalog=ctx.catalogs.diagram_types)
    check_edge_label_overrides(content, fm, result, loc, _display_alias_in(ctx.registry))
    check_groupings_are_identified(fm, result, loc)
    if (stated_type := ctx.catalogs.diagram_types.find_diagram_type(stated_diagram_type(fm))) is not None:
        check_rendering_options(fm, stated_type.rendering_options, result, loc)

    if repo_root is not None:
        check_frontmatter_schema(fm, repo_root, "diagram", result, loc)

    if run_syntax_check:
        result.issues.extend(ctx.puml_syntax.check_one(path, loc))
    return result


def verify_matrix_diagram(
    path: Path, ctx: DiagramRuleContext, *, snapshot: RepositorySnapshot | None = None
) -> VerificationResult:
    """Verify a matrix diagram file, whose body is a markdown table rather than PlantUML."""
    result = VerificationResult(path=path, file_type="diagram")
    loc = str(path)
    content = read_file(path, result, loc, snapshot=snapshot)
    if content is None:
        return result
    fm = parse_frontmatter(content, result, loc)
    if fm is None:
        return result

    _check_common_header(fm, result, loc)
    scope = ctx.scope_for_path(path)
    if ctx.registry is not None:
        _check_scoped_references(ctx, fm, scope, result, loc)
        check_viewpoint_for_diagram_type(
            fm,
            target_kind="matrix",
            runtime_catalogs=ctx.catalogs,
            registry=ctx.registry,
            registry_snapshot=ctx.registry_snapshot,
            result=result,
            loc=loc,
        )
    else:
        result.issues.append(_no_registry_issue(loc))

    check_matrix_markdown_shape(fm, content, result, loc)
    # A matrix body is prose: a table whose cells are markdown links to the elements it relates.
    # The rule that finds a link pointing at nothing had only ever been asked about documents, and
    # every dangling link in this repository was in a matrix — 57 of them, left behind when the
    # model moved under `projects/<slug>/`. Same fact, same code, a second kind of file.
    check_internal_links(content, path, result, loc)
    return result


def _display_alias_in(registry: ArtifactRegistry | None) -> StatedAlias:
    """An entity's display alias as the model records it; none where there is no model to ask."""
    return aliases_stated_in() if registry is None else aliases_stated_in(registry)
