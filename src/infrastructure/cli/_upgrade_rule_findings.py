"""What the current verification rules refuse in the repositories an upgrade ran over.

A release that holds existing content to a rule an earlier one did not apply changes no format, so
no upgrade step reports it: the upgrade answered "current" and the first verification afterwards
answered errors. This is the upgrade saying so itself, for every repository of the run — the tiers
it writes and the enterprise tier it leaves alone — after its steps have applied.

The pass is the one `artifact_verify` runs, built by the same composition, so the upgrade and the
tool cannot disagree about a file. It only reads: nothing is changed for a finding, and a repository
that cannot be verified is reported as such rather than failing the upgrade.
"""

from __future__ import annotations

import contextlib
import sys
from collections.abc import Sequence
from pathlib import Path

from src.application.repository_confinement import repository_path
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.deployment.repository_tiers import RepositoryTiers
from src.domain.repository.upgrade_rule_findings import (
    RULE_FINDINGS_NOTE,
    RULE_PASS_COST_NOTE,
    RefusedArtifact,
    RepositoryRuleFindings,
    RepositoryTier,
    RuleFinding,
    RuleFindingsReport,
)
from src.infrastructure.app_bootstrap import repo_specializations
from src.infrastructure.mcp.artifact_mcp.context import roots_key, sync_refresh_for_roots, verifier_for


def report_rule_findings(tiers: RepositoryTiers) -> RuleFindingsReport:
    """Verify every repository of the run against this version's rules and report what they refuse."""
    if not (tiers.maintained or tiers.owned_upstream):
        return RuleFindingsReport()
    print(RULE_PASS_COST_NOTE, file=sys.stderr)
    return RuleFindingsReport(
        repositories=(
            *(_repository_findings(root, "maintained", _read_together(root, tiers)) for root in tiers.maintained),
            *(
                _repository_findings(root, "enterprise_left_alone", _read_together(root, tiers))
                for root in tiers.owned_upstream
            ),
        )
    )


def _read_together(root: Path, tiers: RepositoryTiers) -> list[Path]:
    """The roots one verifier reads for *root*: an engagement with its enterprise tier, or the root alone.

    A deployment's two tiers are read together, engagement first, because an engagement names
    enterprise artifacts and verified alone would report every such reference as unresolved.
    """
    every = [*tiers.maintained, *tiers.owned_upstream]
    return every if len(every) == 2 else [root]


def _repository_findings(root: Path, tier: RepositoryTier, roots: list[Path]) -> RepositoryRuleFindings:
    try:
        # Standard output carries the report and nothing else — `--json` is parsed — and the verifier
        # announces its pass mode there.
        with contextlib.redirect_stdout(sys.stderr):
            # The upgrade may just have rewritten files this process indexed before it wrote.
            sync_refresh_for_roots(roots)
            if len(roots) == 2:
                repo_specializations(roots[0], roots[1])
            verifier = verifier_for(roots_key(roots), include_registry=True)
            pass_mode, results = verifier.verify_all_reporting_pass_mode(root)
    except Exception as exc:  # noqa: BLE001 - a repository that cannot be verified must not fail the upgrade
        return RepositoryRuleFindings(repo_root=str(root), tier=tier, unverifiable=f"{type(exc).__name__}: {exc}")
    return RepositoryRuleFindings(
        repo_root=str(root),
        tier=tier,
        files_verified=len(results),
        pass_mode=pass_mode,
        artifacts=tuple(_refused(result, root) for result in sorted(results, key=_by_path) if result.errors),
    )


def _by_path(result: VerificationResult) -> str:
    return result.path.as_posix()


def _refused(result: VerificationResult, root: Path) -> RefusedArtifact:
    path = "." if result.path == root else repository_path(result.path, [root])
    return RefusedArtifact(
        path=path,
        findings=tuple(RuleFinding(code=issue.code, message=issue.message) for issue in result.errors),
    )


def print_rule_findings(report: RuleFindingsReport) -> None:
    """The human report: one line for a clean repository, the refused artifacts of any other."""
    if not report.repositories:
        return
    print("\nFindings of the current rules")
    if not all(repository.clean for repository in report.repositories):
        print(f"  {RULE_FINDINGS_NOTE}")
    for repository in report.repositories:
        _print_repository(repository)


def _print_repository(repository: RepositoryRuleFindings) -> None:
    name = repository.repo_root + (" (enterprise tier, not written)" if repository.tier != "maintained" else "")
    if repository.unverifiable is not None:
        print(f"  {name}: could not be verified, so nothing is known about it ({repository.unverifiable})")
        return
    if repository.clean:
        print(f"  {name}: every artifact verifies without an error under this version's rules")
        return
    print(f"  {name}: {repository.errors} error(s) in {len(repository.artifacts)} artifact(s)")
    for artifact in repository.artifacts:
        print(f"    {artifact.path}")
        for line in _finding_lines(artifact.findings):
            print(f"      {line}")


def _finding_lines(findings: Sequence[RuleFinding]) -> list[str]:
    return [f"{finding.code}: {finding.message}" for finding in findings]
