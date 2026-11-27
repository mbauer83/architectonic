"""The structure a diagram type declares, checked over a stored diagram — one rule for every type.

Registered by the core, not by any module: a type that states its structure in its ontology gets
these findings because it stated it. The facts come from `module.structure` and the checks behind
its module rules from `module.structure_checks()`; nothing here names a type.

Over stored content a refusing rule reads as a warning (`as_stored_content_finding`). A diagram
written before a rule existed must not turn the repository red; the write path is where a refusal
bites, and there only for what a write introduces (owner decision Q3).
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.verification.artifact_verifier_types import Issue, VerificationResult
from src.domain.diagrams.structure.content import diagram_content
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.findings import as_stored_content_finding
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule

_ENTITIES = "diagram-entities"
_CONNECTIONS = "connections"
_BINDINGS = "bindings"


def check_declared_structure(
    module: DiagramTypeModule, frontmatter: Mapping[str, object], result: VerificationResult, loc: str,
) -> None:
    declaration = module.structure
    if declaration.is_empty():
        return
    content = diagram_content(
        frontmatter.get(_ENTITIES), frontmatter.get(_CONNECTIONS), frontmatter.get(_BINDINGS),
    )
    result.issues.extend(
        Issue(stored.severity, stored.code, stored.message, loc, details={"subjects": list(stored.subjects)})
        for finding in findings(content, declaration, module.structure_checks())
        for stored in (as_stored_content_finding(finding),)
    )
