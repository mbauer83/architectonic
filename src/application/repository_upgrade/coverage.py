"""D17 coverage invariant: every `ScannedSurface` this plan introduced must have at least
one registered step or read-only detector — enforced here rather than left as a manual
inventory, so a future format surface added without a step fails a test instead of silently
lacking coverage.

`REQUIRED_STEP_IDS_BY_SURFACE` is keyed by every `ScannedSurface` literal
(`typing.get_args`-derived, so a new literal with no entry here is itself a coverage gap).
"""

from __future__ import annotations

from typing import get_args

from src.application.repository_upgrade.registry import StepRegistry
from src.domain.repository.repository_upgrade import ScannedSurface

REQUIRED_STEP_IDS_BY_SURFACE: dict[ScannedSurface, tuple[str, ...]] = {
    "profiles": ("schema-file-scan", "default-schemata-ensure", "default-document-types-ensure"),
    "customizations": ("specialization-declaration-scan", "viewpoint-declaration-scan"),
    "entity_frontmatter": ("unrecognized-structure-scan",),
    "connection_declarations": (
        "connection-metadata-scan", "d15-outgoing-source-entity-long-form", "d23-node-artifact-aggregation-assigned",
    ),
    "diagram_frontmatter": (
        "d9-multiplicity-rename", "viewpoint-application-scan", "d12-grouping-ids-and-drawn-relation-keys",
        "d13-entity-ids-used-names-elements", "d14-drawn-relations-bound", "d16-sequence-deactivate-source",
        "d17-view-derivation-machine-roots", "d18-c4-direction-rendering-option", "d21-archimate-box-switches",
        "d22-archimate-type-boxes-stated",
    ),
    "group_registry": ("group-meta-ontology-archimate-4-rename",),
    "modification_stamps": ("modification-stamp-datetime",),
    "rendered_output": ("d11-rendered-output-under-a-former-slug",),
}


def missing_step_coverage(registry: StepRegistry) -> tuple[str, ...]:
    """Return one message per (surface, required step id) pair not satisfied by *registry*.

    Empty means every declared `ScannedSurface` has its required steps registered.
    """
    registered_ids = {step.id for step in registry.steps()}
    gaps: list[str] = []
    for surface in get_args(ScannedSurface):
        required = REQUIRED_STEP_IDS_BY_SURFACE.get(surface, ())
        if not required:
            gaps.append(f"surface {surface!r} has no required step(s) registered in REQUIRED_STEP_IDS_BY_SURFACE")
            continue
        for step_id in required:
            if step_id not in registered_ids:
                gaps.append(f"surface {surface!r}: required step {step_id!r} is not registered")
    return tuple(gaps)
