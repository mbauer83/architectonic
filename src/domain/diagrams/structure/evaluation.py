"""Every rule a diagram type declares, applied to one diagram's content — the one evaluator.

The canvas, the write path, the part commands and the verifier all ask this, so a rule is checked
the same way wherever content changes. It names no diagram type: every fact about one arrives in the
`StructureDeclaration`, and a rule no facet can state arrives as a check the type module supplies
under the code it has always used (`ModuleRuleCheck`).
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping

from src.domain.diagrams.structure._checks_ends import (
    check_acyclic,
    check_end_bound,
    check_end_multiplicity,
    check_entry,
    check_exclusive_target,
    check_kind_compatibility,
    check_permitted_end,
)
from src.domain.diagrams.structure._checks_fields import (
    check_field_cardinality,
    check_kind_cardinality,
    check_parts,
    check_reference,
    check_required_field,
    check_undrawn,
    check_unique,
    check_value_form,
)
from src.domain.diagrams.structure._checks_order import (
    check_occurrence_order,
    check_paired_markers,
    check_span,
)
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.declaration import ModuleRuleCheck, StructureDeclaration
from src.domain.diagrams.structure.facets import (
    Acyclic,
    EndBound,
    EndMultiplicity,
    Entry,
    ExclusiveTarget,
    Facet,
    FieldCardinality,
    KindCardinality,
    KindCompatibility,
    ModuleRule,
    OccurrenceOrder,
    Ordering,
    PairedMarkers,
    Parts,
    PermittedEnd,
    Reference,
    RequiredField,
    Span,
    Undrawn,
    Unique,
    ValueForm,
)
from src.domain.diagrams.structure.findings import FindingNature, StructureFinding, introduced
from src.domain.verification_findings import SeverityLiteral

_MODULE_SEVERITY: Mapping[str, SeverityLiteral] = {"refuse": "error", "warn": "warning", "advise": "advice"}


def findings(
    content: DiagramContent,
    declaration: StructureDeclaration,
    module_checks: Mapping[str, ModuleRuleCheck] | None = None,
) -> tuple[StructureFinding, ...]:
    """Every finding `content` gives under `declaration`, in facet order."""
    checks = module_checks or {}
    return tuple(finding for facet in declaration.facets for finding in _apply(content, facet, checks))


def _apply(
    content: DiagramContent, facet: Facet, checks: Mapping[str, ModuleRuleCheck],
) -> Iterator[StructureFinding]:
    match facet:
        case EndBound():
            return check_end_bound(content, facet)
        case PermittedEnd():
            return check_permitted_end(content, facet)
        case Parts():
            return check_parts(content, facet)
        case KindCardinality():
            return check_kind_cardinality(content, facet)
        case FieldCardinality():
            return check_field_cardinality(content, facet)
        case RequiredField():
            return check_required_field(content, facet)
        case Ordering():
            return iter(())
        case Span():
            return check_span(content, facet)
        case Reference():
            return check_reference(content, facet)
        case OccurrenceOrder():
            return check_occurrence_order(content, facet)
        case PairedMarkers():
            return check_paired_markers(content, facet)
        case Acyclic():
            return check_acyclic(content, facet)
        case KindCompatibility():
            return check_kind_compatibility(content, facet)
        case ExclusiveTarget():
            return check_exclusive_target(content, facet)
        case EndMultiplicity():
            return check_end_multiplicity(content, facet)
        case ValueForm():
            return check_value_form(content, facet)
        case Unique():
            return check_unique(content, facet)
        case Entry():
            return check_entry(content, facet)
        case Undrawn():
            return check_undrawn(content, facet)
        case ModuleRule():
            return _module_findings(content, facet, checks.get(facet.code))


def _module_findings(
    content: DiagramContent, rule: ModuleRule, check: ModuleRuleCheck | None,
) -> Iterator[StructureFinding]:
    """A module rule's findings, or none where the rule is reported by the module's own contribution."""
    nature: FindingNature = "contradiction"
    for subjects, message in check(content) if check is not None else ():
        yield StructureFinding(
            rule=None, code=rule.code, severity=_MODULE_SEVERITY[rule.severity], nature=nature,
            subjects=subjects, message=message,
        )


def introduced_refusals(
    before: DiagramContent,
    after: DiagramContent,
    declaration: StructureDeclaration,
    module_checks: Mapping[str, ModuleRuleCheck] | None = None,
) -> tuple[StructureFinding, ...]:
    """The refusing findings `after` has that `before` did not — what a save may not introduce (Q3).

    A save refuses gaps as well as contradictions: unlike a single part command, nothing follows it
    that could fill them. What the stored content already broke stays a warning in the verifier.
    """
    return tuple(
        finding for finding in introduced(findings(before, declaration, module_checks),
                                          findings(after, declaration, module_checks))
        if finding.refuses
    )
