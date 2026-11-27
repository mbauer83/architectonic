"""What a structure rule reports, and the one block of codes the generic facets report under.

Each generic facet has one number in E430–E449. The letter says how hard it speaks where it is
reported: a refusing facet is `E` on the write path, which refuses a finding the write introduces
(the delta rule, Q3), and `W` in the verifier, because content stored before the rule existed must
not turn a repository red; a warning facet is `W` everywhere. A module rule keeps the code its type
module has always reported it under, so no rule gains a second one.

The codes are spelled here, once, so the verifier's code register can see them.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from src.domain.diagrams.structure.facets import FacetSeverity
from src.domain.verification_findings import SeverityLiteral

#: Each generic rule's name — what a finding is about — independent of how hard it speaks.
StructureRule = Literal[
    "placement", "end-bound", "permitted-end", "parts", "kind-cardinality", "field-cardinality", "span",
    "reference", "occurrence-order", "paired-markers", "acyclic", "kind-compatibility", "exclusive-target",
    "end-multiplicity", "value-form", "unique", "entry", "deletion", "required-field", "undrawn",
]


@dataclass(frozen=True)
class RuleCodes:
    """One rule's code as a refusal and as a warning: the same number, two letters."""

    refusal: str
    warning: str


#: The generic block. Confirmed free against every code spelled in `src/`, `tests/` and `tools/`
#: when it was allocated; numbers 390–399 named by the plan held only ten of the twenty rules.
STRUCTURE_CODES: Final[Mapping[StructureRule, RuleCodes]] = {
    "placement": RuleCodes("E430", "W430"),
    "end-bound": RuleCodes("E431", "W431"),
    "permitted-end": RuleCodes("E432", "W432"),
    "parts": RuleCodes("E433", "W433"),
    "kind-cardinality": RuleCodes("E434", "W434"),
    "field-cardinality": RuleCodes("E435", "W435"),
    "span": RuleCodes("E436", "W436"),
    "reference": RuleCodes("E437", "W437"),
    "occurrence-order": RuleCodes("E438", "W438"),
    "paired-markers": RuleCodes("E439", "W439"),
    "acyclic": RuleCodes("E440", "W440"),
    "kind-compatibility": RuleCodes("E441", "W441"),
    "exclusive-target": RuleCodes("E442", "W442"),
    "end-multiplicity": RuleCodes("E443", "W443"),
    "value-form": RuleCodes("E444", "W444"),
    "unique": RuleCodes("E445", "W445"),
    "entry": RuleCodes("E446", "W446"),
    "deletion": RuleCodes("E447", "W447"),
    "required-field": RuleCodes("E448", "W448"),
    "undrawn": RuleCodes("E449", "W449"),
}

#: Whether a finding is a gap a later command can fill (a decision whose *else* arm is not drawn
#: yet) or a contradiction only undoing can repair (a second lane for one step). A single part
#: command refuses only contradictions; a save refuses both, when the save introduced them.
FindingNature = Literal["gap", "contradiction"]


@dataclass(frozen=True)
class StructureFinding:
    """One rule a diagram's content breaks, about the nodes or connections it names."""

    rule: StructureRule | None
    code: str
    severity: SeverityLiteral
    nature: FindingNature
    subjects: tuple[str, ...]
    message: str

    @property
    def refuses(self) -> bool:
        return self.severity == "error"

    @property
    def identity(self) -> tuple[str, tuple[str, ...], str]:
        """What makes two findings the same finding — the delta rule compares these."""
        return (self.code, self.subjects, self.message)


def generic_finding(
    rule: StructureRule, severity: FacetSeverity, nature: FindingNature, subjects: tuple[str, ...], message: str,
) -> StructureFinding:
    codes = STRUCTURE_CODES[rule]
    stated: SeverityLiteral
    match severity:
        case "refuse":
            code, stated = codes.refusal, "error"
        case "warn":
            code, stated = codes.warning, "warning"
    return StructureFinding(
        rule=rule,
        code=code,
        severity=stated,
        nature=nature,
        subjects=subjects,
        message=message,
    )


def introduced(
    before: tuple[StructureFinding, ...], after: tuple[StructureFinding, ...],
) -> tuple[StructureFinding, ...]:
    """The findings `after` has that `before` did not — what a change introduced (Q3's delta rule)."""
    known = {finding.identity for finding in before}
    return tuple(finding for finding in after if finding.identity not in known)


def as_stored_content_finding(finding: StructureFinding) -> StructureFinding:
    """How the verifier reports a finding over stored content: a refusal reads as a warning."""
    if not finding.refuses or finding.rule is None:
        return finding
    return StructureFinding(
        rule=finding.rule, code=STRUCTURE_CODES[finding.rule].warning, severity="warning",
        nature=finding.nature, subjects=finding.subjects, message=finding.message,
    )
