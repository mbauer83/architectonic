import re
from pathlib import Path

from src.application.artifacts.parsing import extract_declared_puml_aliases as _extract_declared_puml_aliases_shared
from src.application.modeling.diagram_identities import StatedAlias
from src.application.puml_alias_declarations import declares_an_icon_figure
from src.application.verification.artifact_verifier_types import (
    DIAGRAM_ARTIFACT_TYPES,
    ENTITY_ID_RE,
    Issue,
    Severity,
    VerificationResult,
)
from src.domain.artifact_id import stable_id
from src.domain.diagrams.bindings import Binding, parse_binding
from src.domain.diagrams.diagram_type_field import DIAGRAM_TYPE_KEY, stated_diagram_type
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.markdown_table import tables_in
from src.domain.modules.catalogs import DiagramTypeCatalog
from src.domain.repository.repo_layout import ARTIFACT_SOURCE_SUFFIXES


def check_required_fields(fm: dict, required: frozenset[str], result: VerificationResult, loc: str) -> None:
    for field_name in sorted(required):
        if field_name not in fm or fm[field_name] is None:
            result.issues.append(
                Issue(
                    Severity.ERROR,
                    "E021",
                    f"Required frontmatter field '{field_name}' is missing or null",
                    loc,
                )
            )


def check_artifact_id_entity(fm: dict, result: VerificationResult, loc: str) -> None:
    if "artifact-id" not in fm:
        return
    aid = str(fm["artifact-id"])
    if not ENTITY_ID_RE.match(aid):
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E101",
                f"artifact-id '{aid}' does not match TYPE@epoch.random.name pattern",
                loc,
            )
        )
        return

def check_artifact_type(
    fm: dict,
    valid: frozenset[str],
    label: str,
    result: VerificationResult,
    loc: str,
) -> None:
    if "artifact-type" not in fm:
        return
    artifact_type = str(fm["artifact-type"])
    if artifact_type not in valid:
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E102",
                f"artifact-type '{artifact_type}' is not a recognised {label}",
                loc,
            )
        )


def check_enum(
    fm: dict,
    field_name: str,
    valid: frozenset[str],
    result: VerificationResult,
    loc: str,
) -> None:
    if field_name not in fm or fm[field_name] is None:
        return
    value = str(fm[field_name])
    if value not in valid:
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E022",
                (f"Field '{field_name}' has invalid value '{value}'; expected one of: {sorted(valid)}"),
                loc,
            )
        )


def check_section(
    content: str,
    section: str,
    *,
    required: bool,
    result: VerificationResult,
    loc: str,
) -> None:
    marker = f"<!-- {section} -->"
    if marker in content:
        return
    severity = Severity.ERROR if required else Severity.WARNING
    code = "E031" if required else "W031"
    msg = f"Section marker '{marker}' is {'absent' if required else 'absent (optional for connections)'}"
    result.issues.append(Issue(severity, code, msg, loc))


#: An entity's display alias, read from its record; None for an id the model does not hold.
DisplayAliasOf = StatedAlias


def check_puml_structure(
    content: str, fm: dict, result: VerificationResult, loc: str, *, diagram_type_catalog: DiagramTypeCatalog,
    display_alias_of: DisplayAliasOf,
) -> None:
    if "@startuml" not in content:
        result.issues.append(Issue(Severity.ERROR, "E304", "@startuml marker is missing", loc))
    if "@enduml" not in content:
        result.issues.append(Issue(Severity.ERROR, "E305", "@enduml marker is missing", loc))

    body_lines = [line for line in content.splitlines() if not line.lstrip().startswith("'")]
    has_visible_title = any(re.match(r"^\s*title(\s|$)", line, flags=re.IGNORECASE) for line in body_lines)
    if not has_visible_title:
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E308",
                "Diagram must include a visible title line (for example: 'title <diagram name>')",
                loc,
            )
        )

    diagram_type = stated_diagram_type(fm)
    if "archimate" in diagram_type or "usecase" in diagram_type:
        has_stereotypes = "_archimate-stereotypes.puml" in content
        has_inlined_archimate = (
            "skinparam rectangle<<" in content and "hide stereotype" in content
        ) or "sprite $archimate_" in content
        has_inline_declarations = bool(
            re.search(r'rectangle\s+"[^"]*"\s+<<\w+>>', content)
        ) or any(declares_an_icon_figure(line) for line in content.splitlines())
        if not has_stereotypes and not has_inlined_archimate and not has_inline_declarations:
            result.issues.append(
                Issue(
                    Severity.ERROR,
                    "E303",
                    (
                        "ArchiMate/use-case diagram must include "
                        "_archimate-stereotypes.puml or use inline ArchiMate element declarations"
                    ),
                    loc,
                )
            )

    # A body draws an entity by declaring its alias, or by a part a binding ties to it: a lifeline, a
    # classifier or an action is named by its diagram-local id, so a bound entity's alias is never there.
    # Asked only of declaring bodies, every type rendered from its own records went unchecked, C4
    # included, whose body declares each model element under its display alias.
    _check_entity_aliases_declared(content, fm, result, loc, display_alias_of)


def _check_entity_aliases_declared(
    content: str, fm: dict, result: VerificationResult, loc: str, display_alias_of: DisplayAliasOf,
) -> None:
    """E309: `entity-ids-used` names an entity whose alias the body does not declare and no binding
    draws a part for — a recorded id the picture does not draw.

    The message names both ways of drawing it, because the rule cannot tell which the diagram's type
    offers: an activity body is rendered from its steps and has nowhere to declare an alias, and told
    only to declare one its author had no remedy to follow.

    The alias is the entity's record's. This used to find the entity's file under the diagram's path two
    levels up, which is the repository only for a diagram stored directly in the catalogue: for one in a
    group's folder it looked in the catalogue, found nothing, and reported nothing, so a projected diagram
    recording two dozen entities it did not draw verified clean.
    """
    entity_ids = fm.get("entity-ids-used")
    if not isinstance(entity_ids, list):
        return

    declared_aliases = _extract_declared_puml_aliases(content)
    bound = _bound_entities(fm)
    for eid in entity_ids:
        eid_str = str(eid)
        alias = display_alias_of(eid_str)
        if stable_id(eid_str) in bound:
            continue
        if alias and normalize_puml_alias(alias) not in declared_aliases:
            result.issues.append(Issue(
                Severity.ERROR, "E309",
                f"entity-ids-used references '{eid_str}', which the diagram does not draw: the body "
                f"declares no alias '{alias}' and no binding ties a part to it. Draw it, bind a part "
                "to it (a lane, a step, a lifeline), or take it off entity-ids-used",
                loc,
            ))


def _bound_entities(fm: dict) -> frozenset[str]:
    """The entities a binding of the diagram ties one of its parts to: drawn by that part."""
    raw = fm.get("bindings")
    bindings = [_binding_or_none(item) for item in raw] if isinstance(raw, list) else []
    return frozenset(stable_id(b.target.entity_id) for b in bindings if b is not None and b.target.entity_id)


def _binding_or_none(raw: object) -> Binding | None:
    """A binding as the model reads it, or None for one the binding rules report as malformed."""
    if not isinstance(raw, dict):
        return None
    try:
        return parse_binding(raw)
    except ValueError:
        return None


def _extract_declared_puml_aliases(content: str) -> set[str]:
    return _extract_declared_puml_aliases_shared(content)


def check_diagram_artifact_type(fm: dict, result: VerificationResult, loc: str) -> None:
    check_artifact_type(fm, DIAGRAM_ARTIFACT_TYPES, "diagram artifact type", result, loc)


def check_internal_links(content: str, path: Path, result: VerificationResult, loc: str) -> None:
    """W156 (an internal link must be relative) and W155 (it must resolve to something).

    Shared rather than document-only, because prose carrying links is not a property of documents:
    a matrix diagram's body is a markdown table of links, and the rule that finds a link pointing
    at nothing had never been asked about one. A link that no longer resolves is the same fact
    wherever it is written, so it keeps one code rather than gaining a second for a second file
    type.

    The link reading is `references_from`, which is the one reading of what a document's prose
    refers to. This rule used to carry its own regex, making three.

    Every artifact source counts, not markdown alone: a diagram's source is `.puml` unless its
    notation is markdown, so a rule that watched only `.md` could not see a link to most of the
    diagrams in a repository — and a document type can now *require* one.
    """
    from src.application.document_links import (  # noqa: PLC0415
        is_absolute_href,
        references_from,
        strip_anchor,
    )

    for reference in references_from(content, directory=path.parent):
        file_href = strip_anchor(reference.href)
        if Path(file_href).suffix not in ARTIFACT_SOURCE_SUFFIXES:
            continue
        if is_absolute_href(file_href):
            result.issues.append(Issue(
                Severity.WARNING, "W156",
                f"Absolute internal link must be relative: '{file_href}'", loc,
            ))
            continue
        if not reference.target.exists():
            result.issues.append(Issue(
                Severity.WARNING, "W155", f"Unresolvable internal link: '{file_href}'", loc,
            ))


def unresolvable_id_link_issues(artifact_ids: list[str], loc: str) -> list[Issue]:
    """W155 for each link written with an artifact id that names no artifact.

    The same fact as a path to no file, so the same code. It is not found by `check_internal_links`
    because the verifier is not given the repository's ids: the write that expands id-form links is,
    and it asks `unresolved_id_links` and reports what that answers through here.
    """
    return [
        Issue(
            Severity.WARNING, "W155",
            f"Unresolvable internal link: '{artifact_id}' — no artifact of this repository has that id. "
            "Link an artifact by the id the repository lists it under, or by a relative path.",
            loc,
        )
        for artifact_id in artifact_ids
    ]


def check_matrix_markdown_shape(fm: dict, content: str, result: VerificationResult, loc: str) -> None:
    """W321 (should declare diagram-type: matrix) and W322 (no table markup found)."""
    if DIAGRAM_TYPE_KEY in fm and stated_diagram_type(fm) != "matrix":
        result.issues.append(Issue(
            Severity.WARNING, "W321",
            "Markdown diagram file under diagram-catalog/diagrams should use diagram-type: matrix", loc,
        ))
    if not tables_in(content):
        result.issues.append(Issue(
            Severity.WARNING, "W322",
            "Matrix diagram markdown has no table markup; expected at least one matrix table", loc,
        ))
