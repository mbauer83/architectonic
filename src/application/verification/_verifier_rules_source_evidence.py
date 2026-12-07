"""The source-evidence block's unit rules, as findings.

What the unit requires is `src.domain.source_evidence.block`'s to say; this module words each breach as
a finding. One function for an element's decoded attributes and a connection's metadata block alike,
because the block is the same three keys in both places.

* **W051** — a revision or paths stated without a repository.
* **W052** — a line range no revision pins.
* **W053** — a path the cited-path syntax does not permit.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.verification.artifact_verifier_types import Issue, Severity
from src.domain.source_evidence.block import (
    SOURCE_PATHS,
    SOURCE_REPOSITORY,
    SOURCE_REVISION,
    RangeWithoutRevision,
    SourceEvidenceBreach,
    StatedWithoutRepository,
    block_breaches,
)
from src.domain.source_evidence.cited_path import UnreadableCitation


def _issue(breach: SourceEvidenceBreach, subject: str, loc: str) -> Issue:
    match breach:
        case StatedWithoutRepository(attribute=attribute):
            return Issue(
                Severity.WARNING, "W051",
                f"Source evidence ({subject}): '{attribute}' is stated without '{SOURCE_REPOSITORY}', "
                "so it cites nothing",
                loc,
            )
        case RangeWithoutRevision(path=path):
            return Issue(
                Severity.WARNING, "W052",
                f"Source evidence ({subject}): '{path}' cites a line range and no '{SOURCE_REVISION}' pins it",
                loc,
            )
        case UnreadableCitation(text=text, reason=reason):
            return Issue(
                Severity.WARNING, "W053",
                f"Source evidence ({subject}): '{text}' in '{SOURCE_PATHS}' is not a cited path: {reason}",
                loc,
            )


def source_evidence_issues(values: Mapping[str, object], *, subject: str, loc: str) -> list[Issue]:
    """A finding for each unit rule the source-evidence block in *values* breaks."""
    return [_issue(breach, subject, loc) for breach in block_breaches(values)]
