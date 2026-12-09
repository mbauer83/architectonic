from collections.abc import Sequence
from pathlib import Path
from typing import Any

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.application.repository_confinement import canonical, holding_root, repository_path
from src.application.response_contract import Detail
from src.application.response_shaping import project_page
from src.application.verification.advice_report import verify_report
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_types import (
    VerificationFileType,
    VerificationResult,
    count_severities,
)
from src.application.verification.evaluation import PassCancellation
from src.domain.paging import MAX_LIMIT, PageRequest
from src.domain.repository.artifact_location import ArtifactKindName, artifact_kind_at
from src.infrastructure.app_bootstrap import repo_specializations
from src.infrastructure.mcp.artifact_mcp.context import RepoScope, resolve_repo_roots, roots_key, verifier_for
from src.infrastructure.mcp.artifact_mcp.verify_page import file_issues_page, findings_page, repository_names
from src.infrastructure.mcp.read_tool_responses import ARTIFACT_VERIFICATION_PAGE_SIZE, FIELDS_HINT, page_size
from src.infrastructure.mcp.retired_argument_names import still_accepted
from src.infrastructure.mcp.tool_annotations import READ_ONLY
from src.infrastructure.verification.pass_runner import (
    VerificationAlreadyRunning,
    run_verification_pass,
)
from src.infrastructure.workspace.mutation_gate import get_workspace_gate

#: A pass that answered no files: the page envelope, empty, so every answer has the same shape.
_NO_RESULTS: dict[str, Any] = {"items": [], "next_cursor": None, "total": 0}


def _kind_at(path: Path, roots: Sequence[Path]) -> ArtifactKindName | None:
    """The kind the repository layout gives *path* under whichever root holds it; None when none does."""
    root = holding_root(path, roots)
    return artifact_kind_at(canonical(path).relative_to(root)) if root is not None else None


async def artifact_verify(
    path: str | None = None,
    *,
    file_type: VerificationFileType | None = None,
    include_diagrams: bool = True,
    detail: Detail = "summary",
    confirm_full_pass: bool = False,
    repo_root: str | None = None,
    repo_scope: RepoScope = "both",
    limit: int | None = None,
    cursor: str | None = None,
    fields: list[str] | None = None,
) -> dict[str, Any]:
    roots = resolve_repo_roots(
        repo_scope=repo_scope,
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=None,
    )
    if len(roots) == 2:
        repo_specializations(roots[0], roots[1])
    key = roots_key(roots)
    repositories = repository_names(repo_scope, roots)
    verifier = verifier_for(key, include_registry=True)
    request = PageRequest(page_size("artifact_verify", limit), cursor)

    if path is not None:
        p = Path(path).expanduser()
        if not p.is_absolute():
            p = roots[0] / p
        inferred = file_type or _kind_at(p, roots)
        if inferred is None:
            return {
                "ok": False,
                "error": "not an artifact file",
                "message": (
                    f"{repository_path(p, roots)} holds no artifact where it sits in the repository layout. "
                    "Pass file_type to verify it as one anyway."
                ),
            }
        result = verifier.verify_as(inferred, p)
        # One file's report grows with what the file gets wrong, so its findings are a page like any
        # other: `limit` and `cursor` cut them, and `fields` narrows each.
        return project_page({
            "path": repository_path(result.path, roots),
            "file_type": result.file_type,
            "valid": result.valid,
            # A kind no verifier is bound to answers `unverified`, which `valid` already counts as not passed.
            "outcome": result.outcome,
            "counts": {"errors": result.counts.errors, "warnings": result.counts.warnings,
                       "advice": result.counts.advice},
            **file_issues_page(result, roots=roots, request=request, detail=detail),
            "repositories": list(repositories.values()),
            "repo_scope": repo_scope,
        }, fields, rows="issues")

    # A full pass re-verifies every file and takes minutes on a cold cache. Answering that with
    # silence cost an operator a 30-minute client timeout and a backend that looked hung; answering
    # it with the reason costs milliseconds. `ARCH_MODEL_VERIFY_MODE=full` is consent already, so
    # `pending_full_pass_reason` returns None under it and CI is unaffected.
    if not confirm_full_pass:
        pending = {
            repository: reason
            for root, repository in repositories.items()
            if (reason := verifier.pending_full_pass_reason(root, include_diagrams=include_diagrams))
        }
        if pending:
            return {
                "repositories": list(repositories.values()),
                "repo_scope": repo_scope,
                "include_diagrams": include_diagrams,
                "pass_mode": {root: "full-required" for root in pending},
                "full_pass_required": pending,
                "files_to_verify": {
                    name: verifier.count_verifiable_files(root, include_diagrams=include_diagrams)
                    for root, name in repositories.items() if name in pending
                },
                "message": (
                    "A full pass is required and was not confirmed. It re-verifies every file and "
                    "takes minutes on a cold cache. Re-call with confirm_full_pass=true, or set "
                    "ARCH_MODEL_VERIFY_MODE=full for callers that cannot confirm."
                ),
                **_NO_RESULTS,
            }

    # Batch verify: every resolved root — the description promises repo_scope
    # "both", and answering for the engagement repo alone under that contract
    # silently under-reported enterprise-side errors.
    try:
        pass_modes, results = await run_verification_pass(
            key,
            lambda cancellation: _verify_every_root(
                verifier, repositories, include_diagrams=include_diagrams, cancellation=cancellation
            ),
        )
    except VerificationAlreadyRunning:
        return {
            "repositories": list(repositories.values()),
            "repo_scope": repo_scope,
            "include_diagrams": include_diagrams,
            "pass_mode": dict.fromkeys(repositories.values(), "already-running"),
            "message": (
                "A verification pass over these roots is already running. It is refused rather than "
                "queued: a second pass would wait minutes to report what the first is about to say. "
                "Re-call once it has answered."
            ),
            **_NO_RESULTS,
        }
    # Advice is reported apart: the findings say what is wrong, and the advice that follows them says
    # what may be a deliberate choice — listed by element status in the summary, every one in full.
    report = verify_report(results)
    counted = count_severities(i.severity for r in results for i in r.issues)
    total = len(results)
    total_valid = sum(1 for r in results if r.valid)
    total_unverified = sum(1 for r in results if r.outcome == "unverified")
    files_by_type: dict[str, int] = {}
    for r in results:
        files_by_type[r.file_type] = files_by_type.get(r.file_type, 0) + 1
    page = findings_page(
        [r for r in report.results if r.issues or not r.valid],
        report.listed_by_file("all" if detail == "full" else "by-status"),
        roots=roots, repo_scope=repo_scope, request=request, detail=detail,
    )
    return project_page({
        "repositories": list(repositories.values()),
        "repo_scope": repo_scope,
        "include_diagrams": include_diagrams,
        # Which pass answered, per root: "full" re-verified every file (minutes on a cold
        # cache), "incremental-cached" returned stored results, "incremental" verified only
        # what changed. Reported so a caller can tell a first-run cost from a hang.
        "pass_mode": pass_modes,
        "counts": {
            # files = every artifact file the verifier enumerated across all model roots
            # (legacy model/ + every projects/<slug>/model/), diagrams and documents.
            # files_by_type breaks that total down so the number's meaning is explicit.
            "files": total,
            "files_by_type": files_by_type,
            "valid_files": total_valid,
            # Verified and found wrong. A file nothing verified is neither valid nor invalid.
            "invalid_files": total - total_valid - total_unverified,
            "unverified_files": total_unverified,
            "errors": counted.errors,
            "warnings": counted.warnings,
            # Advice never makes a file invalid. Counted on its own, and by the status of the element
            # it is about: a draft's advice is a count here and nothing more.
            "advice": counted.advice,
            "advice_by_status": report.advice_by_status(),
        },
        **page,
    }, fields)


def _verify_every_root(
    verifier: ArtifactVerifier,
    repositories: dict[Path, str],
    *,
    include_diagrams: bool,
    cancellation: PassCancellation,
) -> tuple[dict[str, str], list[VerificationResult]]:
    """One pass per root, off the event loop. Runs on the verification worker."""
    pass_modes: dict[str, str] = {}
    results: list[VerificationResult] = []
    for root, repository in repositories.items():
        # Exclusivity covers reading the tree, not judging it. Acquisition is ~0.2 s for this corpus
        # where a full pass is minutes, so a write waits for the read, not for the verification.
        with get_workspace_gate().reading():
            snapshot = verifier.acquire(root, include_diagrams=include_diagrams)
        mode, root_results = verifier.verify_all_reporting_pass_mode(
            root, include_diagrams=include_diagrams, snapshot=snapshot, cancellation=cancellation
        )
        pass_modes[repository] = mode
        results.extend(root_results)
    return pass_modes, results


# Keep the original functions as thin aliases for direct callers / tests.
async def artifact_verify_file(
    path: str,
    *,
    file_type: VerificationFileType | None = None,
    repo_root: str | None = None,
    repo_scope: RepoScope = "both",
) -> dict[str, Any]:
    return await artifact_verify(
        path,
        file_type=file_type,
        repo_root=repo_root,
        repo_scope=repo_scope,
    )


async def artifact_verify_all(
    *,
    include_diagrams: bool = True,
    detail: Detail = "summary",
    confirm_full_pass: bool = False,
    repo_root: str | None = None,
    repo_scope: RepoScope = "both",
) -> dict[str, Any]:
    return await artifact_verify(
        include_diagrams=include_diagrams,
        detail=detail,
        confirm_full_pass=confirm_full_pass,
        repo_root=repo_root,
        repo_scope=repo_scope,
    )


def register_verify_tools(mcp: MCPServer) -> None:
    mcp.tool(
        name="artifact_verify",
        title="Artifact Verifier",
        description=(
            "Verify one file or all model files. "
            "Pass path= to verify a single entity/connection/diagram file "
            "(absolute or relative to repo_root; "
            "file_type is inferred if omitted): the answer states the file's verdict and counts, and "
            "its findings under issues, one page at a time. "
            "Omit path to verify the entire repository — returns issue "
            "counts and, one page at a time, the findings: each row is one finding, naming its file "
            "by its repository and its path inside it, its message by message_key, and messages "
            "states each key's sentence once. A file nothing verified is a row with no finding. "
            f"On both, limit counts findings (default {ARTIFACT_VERIFICATION_PAGE_SIZE}, at most {MAX_LIMIT}); "
            "total counts them all, and next_cursor, when not null, is passed back as cursor. "
            "Advice (modelling heuristics that may be deliberate, codes A…) is reported apart: it never "
            "makes a file invalid, counts.advice and counts.advice_by_status count it all, and its rows "
            "(severity advice) follow every error and warning; the summary lists only advice on "
            "active elements, 'full' lists every one. "
            "Acknowledge one with artifact_edit_entity(accepted_advice=[{code, reason}]). "
            "detail='summary' (default) leaves out a finding's details where they are large and "
            "states their size as details_omitted_bytes; 'full' gives every finding's details. "
            + FIELDS_HINT
            + still_accepted("return_mode") +
            "\n\nRepo selection: repo_scope defaults to both (engagement + enterprise)."
        ),
        annotations=READ_ONLY,
        structured_output=True,
    )(artifact_verify)
