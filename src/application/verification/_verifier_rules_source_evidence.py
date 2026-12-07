"""The source-evidence block's unit rules, as findings.

What the unit requires is `src.domain.source_evidence.block`'s to say; this module words each breach as
a finding. One function for an element's decoded attributes and a connection's metadata block alike,
because the block is the same three keys in both places.

* **W051** — a revision or paths stated without a repository.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.application.verification.artifact_verifier_types import Issue, Severity
from src.domain.source_evidence.block import (
    SOURCE_REPOSITORY,
    SourceEvidenceBreach,
    StatedWithoutRepository,
    block_breaches,
)


def _issue(breach: SourceEvidenceBreach, subject: str, loc: str) -> Issue:
    match breach:
        case StatedWithoutRepository(attribute=attribute):
            return Issue(
                Severity.WARNING, "W051",
                f"Source evidence ({subject}): '{attribute}' is stated without '{SOURCE_REPOSITORY}', "
                "so it cites nothing",
                loc,
            )


def source_evidence_issues(values: Mapping[str, object], *, subject: str, loc: str) -> list[Issue]:
    """A finding for each unit rule the source-evidence block in *values* breaks."""
    return [_issue(breach, subject, loc) for breach in block_breaches(values)]
