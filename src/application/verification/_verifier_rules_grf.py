"""Global-artifact-reference verifier rules."""

from __future__ import annotations

from typing import TYPE_CHECKING

from src.application.modeling.enterprise_reference import (
    GLOBAL_ARTIFACT_ID,
    GLOBAL_ARTIFACT_KIND,
)
from src.application.verification.artifact_verifier_types import Issue, Severity, VerificationResult
from src.domain.artifact_id import stable_id

if TYPE_CHECKING:
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry

#: Per kind a reference may stand for: the warning and error codes, the plural a warning names, and how the
#: error qualifies the artifact.
_CODES: dict[str, tuple[str, str, str, str]] = {
    "entity": ("W141", "E141", "entities", ""),
    "document": ("W143", "E143", "documents", " (document)"),
    "diagram": ("W144", "E144", "diagrams", " (diagram)"),
}


def enterprise_artifact_ids(registry: "ArtifactRegistry", kind: str) -> frozenset[str] | None:
    """The stable ids of what the enterprise holds of `kind` — entity, document or diagram — as a reference to
    one is resolved; None for a kind no reference stands for. The one reading of whether a reference resolves,
    for the verifier and for the cleanup of broken references."""
    match kind:
        case "entity":
            held = registry.enterprise_entity_ids()
        case "document":
            held = registry.enterprise_document_ids()
        case "diagram":
            held = registry.enterprise_diagram_ids()
        case _:
            return None
    return frozenset(stable_id(one) for one in held)


def check_global_artifact_reference(
    fm: dict,
    registry: "ArtifactRegistry | None",
    result: VerificationResult,
    loc: str,
) -> None:
    """Validate a global-artifact-reference entity.

    E140: global-artifact-id missing or empty.
    E142: global-artifact-type missing or empty.
    E141: referenced enterprise entity does not exist (artifact_type=entity).
    E143: referenced enterprise document does not exist (artifact_type=document).
    E144: referenced enterprise diagram does not exist (artifact_type=diagram).
    W141/W143/W144: cannot verify because enterprise repo is not loaded.
    """
    global_id = fm.get(GLOBAL_ARTIFACT_ID)
    if not global_id:
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E140",
                f"global-artifact-reference is missing required '{GLOBAL_ARTIFACT_ID}' field",
                loc,
            )
        )
        return

    artifact_type = fm.get(GLOBAL_ARTIFACT_KIND)
    if not artifact_type:
        result.issues.append(
            Issue(
                Severity.ERROR,
                "E142",
                f"global-artifact-reference is missing required '{GLOBAL_ARTIFACT_KIND}' field",
                loc,
            )
        )
        return

    if registry is None:
        result.issues.append(
            Issue(
                Severity.WARNING,
                "W141",
                f"Cannot verify global-artifact-id '{global_id}': enterprise repo not loaded",
                loc,
            )
        )
        return

    codes = _CODES.get(str(artifact_type))
    held = enterprise_artifact_ids(registry, str(artifact_type))
    if codes is None or held is None:
        return
    warning, error, plural, qualifier = codes
    if not held:
        result.issues.append(Issue(
            Severity.WARNING, warning,
            f"Cannot verify global-artifact-id '{global_id}': no enterprise {plural} in registry", loc,
        ))
    elif stable_id(global_id) not in held:
        result.issues.append(Issue(
            Severity.ERROR, error,
            f"global-artifact-id '{global_id}' does not exist in the enterprise repository{qualifier}", loc,
        ))
