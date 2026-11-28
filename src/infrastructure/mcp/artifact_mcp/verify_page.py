"""One page of a whole-repository verification, as `artifact_verify` answers it.

A pass over the repository finds a result per file, and the files with something to say grow with
the model: the evaluation measured a page of them far over the tool budget. They are paged by where
each file sits — the repository it is in, then its path inside it — and a row names the file by that
pair rather than by an absolute path, which is machine-local and was most of a row's bytes.

A verifier's message is a template per code, so a page's findings state each message once, in
`messages`, and a finding names its message by `message_key` — the same shape the assurance
verification answers, keyed over the whole collection so a sentence keys the same on every page.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path
from typing import Any, Literal

from src.application.repository_confinement import canonical
from src.application.response_shaping import page_body, state_once, text_keys
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.paging import PageRequest, SortKey, page_in_order
from src.infrastructure.mcp.artifact_mcp.formatting import as_issue_dict, as_verification_result_dict

#: Which repository each resolved root is, in the order `resolve_repo_roots` answers them.
_REPOSITORIES: dict[str, tuple[str, ...]] = {
    "both": ("engagement", "enterprise"),
    "engagement": ("engagement",),
    "enterprise": ("enterprise",),
}


def _located(path: Path, roots: Sequence[Path], repo_scope: str) -> tuple[str, str]:
    """(the repository a file is in, its path inside that repository)."""
    names = _REPOSITORIES.get(repo_scope, ())
    for index, root in enumerate(roots):
        try:
            relative = canonical(path).relative_to(canonical(root))
        except ValueError:
            continue
        return (names[index] if index < len(names) else f"root-{index}", relative.as_posix())
    return ("elsewhere", path.name)


def _row(result: VerificationResult, where: tuple[str, str], return_mode: Literal["summary", "full"]) -> dict[str, Any]:
    repository, path = where
    detail = (
        dict(as_verification_result_dict(result), outcome=result.outcome)
        if return_mode == "full"
        else {
            "file_type": result.file_type,
            "valid": result.valid,
            "outcome": result.outcome,
            "issues": [as_issue_dict(issue) for issue in result.issues],
        }
    )
    return {**detail, "repository": repository, "path": path}


def results_page(
    results: Sequence[VerificationResult],
    *,
    roots: Sequence[Path],
    repo_scope: str,
    return_mode: Literal["summary", "full"],
    request: PageRequest,
) -> dict[str, Any]:
    """The page `request` asks for of the files with something to say, and the messages they repeat."""
    located = [(result, _located(Path(result.path), roots, repo_scope)) for result in results]

    def position(entry: tuple[VerificationResult, tuple[str, str]]) -> SortKey:
        return entry[1]

    cut = page_in_order(located, key=position, request=request)
    # Keyed over every file in the order the pages walk, so a sentence keys the same on each page.
    keys = text_keys(
        (issue.code, issue.message) for result, _where in sorted(located, key=position) for issue in result.issues
    )
    rows = [_row(result, where, return_mode) for result, where in cut.items]
    issues = [issue for row in rows for issue in row.get("issues", [])]
    messages, slimmed = state_once(issues, family="code", field="message", keys=keys)
    remaining = iter(slimmed)
    items = [{**row, "issues": [next(remaining) for _ in row.get("issues", [])]} for row in rows]
    body = {**page_body(cut), "items": items}
    return {**body, "messages": messages} if messages else body
