"""What became of each promoted artifact on the engagement's side, and which originals a promotion still owes.

A promotion commits the enterprise's side first and then replaces each promoted engagement artifact with a
reference (`promote_references`). That second step is not one transaction with the first, by design: undoing
the enterprise copies while the originals are already going would lose the artifact on both sides. So the
answer names every promoted artifact by outcome, and a promotion of the same selection completes the step:
an artifact the enterprise holds under the id the engagement still holds an original of is owed a reference
(`originals_still_held`), and is replaced without the enterprise being written again.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.application.verification.artifact_verifier import ArtifactRegistry
from src.infrastructure.artifact_index import shared_artifact_index

#: What became of one promoted artifact in the engagement.
ReplacementOutcome = Literal["replaced", "still_original"]


@dataclass(frozen=True, slots=True)
class ReferenceReplacement:
    """One promoted artifact on the engagement's side: replaced by a reference, or still an original."""

    artifact_id: str
    kind: str
    outcome: ReplacementOutcome
    reference_id: str | None = None
    #: Why an original is still held; None where it was replaced.
    reason: str | None = None


def engagement_files(engagement_root: Path) -> ArtifactRegistry:
    """The engagement's own artifacts by id: where an id is held on both sides, the engagement's file.

    Read from the engagement's shared index as it stands: every write keeps it current, a promotion's
    own included (`execute_promotion` tells it each file it changed). It was refreshed here, which
    rescanned the whole repository on every promotion plan, a dry run included (about 0.7 s on the
    self-model), and twice more in an execution."""
    return ArtifactRegistry(shared_artifact_index(engagement_root))


def originals_still_held(already_in_enterprise: Sequence[str], engagement_root: Path) -> list[str]:
    """Of the selected artifacts the enterprise holds under the same id, those the engagement still holds the
    original of: an earlier promotion committed them and did not replace them with a reference."""
    held_here = engagement_files(engagement_root).find_file_by_id
    return [artifact_id for artifact_id in already_in_enterprise if held_here(artifact_id) is not None]


def unfinished(replacements: Iterable[ReferenceReplacement]) -> str | None:
    """The warning for the originals a promotion left, naming each; None where every one was replaced."""
    left = [one for one in replacements if one.outcome == "still_original"]
    if not left:
        return None
    named = "; ".join(f"{one.artifact_id} ({one.reason})" for one in left)
    return (
        f"The enterprise repository holds every promoted artifact and was not rolled back, but {len(left)} "
        f"engagement original(s) were not replaced by a reference: {named}. Promote the same selection again "
        "to complete it: the enterprise copies are kept as they are, and each original still held is replaced "
        "by a reference (the plan lists them under originals_to_replace)."
    )
