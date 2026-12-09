"""What an upgrade reports about content the current verification rules refuse.

A release may hold existing content to a rule an earlier release did not apply. No format step is
involved: the files are in the current format and nothing rewrites them, so the upgrade's own findings
stay silent while the first verification after it reports errors. These value objects carry that
answer in the upgrade report: per repository, the artifacts that verify with an error under this
version, each finding by its rule code and the rule's own sentence, which states the remedy.

They are a report and nothing else. An upgrade never changes content for them, and they never
change its outcome or exit status.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

RULE_FINDINGS_NOTE = (
    "These are findings of this version's verification rules on content that is already there. "
    "They are not format steps: the upgrade changed nothing for them, and each one is resolved by "
    "editing the artifact as its sentence says."
)

RULE_PASS_COST_NOTE = (
    "Verifying every artifact against this version's rules. A full pass reads every file and renders "
    "every diagram, which takes minutes on a large repository; a later run answers from the "
    "verifier's cache."
)

RepositoryTier = Literal["maintained", "enterprise_left_alone"]


@dataclass(frozen=True)
class RuleFinding:
    """One error a rule reports, by its code and the rule's sentence."""

    code: str
    message: str

    def to_dict(self) -> dict[str, object]:
        return {"code": self.code, "message": self.message}


@dataclass(frozen=True)
class RefusedArtifact:
    """One artifact that verifies with at least one error, by its path inside its repository."""

    path: str
    findings: tuple[RuleFinding, ...]

    def to_dict(self) -> dict[str, object]:
        return {"path": self.path, "findings": [finding.to_dict() for finding in self.findings]}


@dataclass(frozen=True)
class RepositoryRuleFindings:
    """One repository's answer: which of its artifacts the current rules refuse.

    ``unverifiable`` states why the repository could not be verified at all; it then has no
    artifacts listed, and that is not a statement that it is clean.
    """

    repo_root: str
    tier: RepositoryTier
    files_verified: int = 0
    pass_mode: str | None = None
    artifacts: tuple[RefusedArtifact, ...] = ()
    unverifiable: str | None = None

    @property
    def errors(self) -> int:
        return sum(len(artifact.findings) for artifact in self.artifacts)

    @property
    def clean(self) -> bool:
        return self.unverifiable is None and not self.artifacts

    def to_dict(self) -> dict[str, object]:
        return {
            "repo_root": self.repo_root,
            "tier": self.tier,
            "files_verified": self.files_verified,
            "pass_mode": self.pass_mode,
            "errors": self.errors,
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "unverifiable": self.unverifiable,
        }


@dataclass(frozen=True)
class RuleFindingsReport:
    """Every repository of a run, as the current rules read it."""

    repositories: tuple[RepositoryRuleFindings, ...] = ()

    def to_dict(self) -> dict[str, object]:
        return {
            "note": RULE_FINDINGS_NOTE,
            "content_changed": False,
            "repositories": [repository.to_dict() for repository in self.repositories],
        }
