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
from typing import Any

from src.application.repository_confinement import canonical, holding_root, repository_path
from src.application.response_shaping import page_body, state_once, text_keys
from src.application.verification._issue_serialization import diagnostic_text
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.paging import PageRequest, SortKey, page_in_order
from src.infrastructure.mcp.artifact_mcp.formatting import as_issue_dict

#: Which repository each resolved root is, in the order `resolve_repo_roots` answers them.
_REPOSITORIES: dict[str, tuple[str, ...]] = {
    "both": ("engagement", "enterprise"),
    "engagement": ("engagement",),
    "enterprise": ("enterprise",),
}


def repository_names(repo_scope: str, roots: Sequence[Path]) -> dict[Path, str]:
    names = _REPOSITORIES[repo_scope]
    return {canonical(root): names[index] for index, root in enumerate(roots)}


def _located(path: Path, repositories: dict[Path, str]) -> tuple[str, str]:
    """The repository a file is in and its path inside that repository."""
    holder = holding_root(path, repositories)
    repository = repositories[holder] if holder is not None else "elsewhere"
    return repository, repository_path(path, (holder,) if holder is not None else ())


def _row(
    result: VerificationResult, where: tuple[str, str], roots: Sequence[Path],
) -> dict[str, Any]:
    repository, path = where
    return {
        "repository": repository,
        "path": path,
        "file_type": result.file_type,
        "valid": result.valid,
        "outcome": result.outcome,
        "issues": [as_issue_dict(issue, roots=roots) for issue in result.issues],
    }


def results_page(
    results: Sequence[VerificationResult],
    *,
    roots: Sequence[Path],
    repo_scope: str,
    request: PageRequest,
) -> dict[str, Any]:
    """The page `request` asks for of the files with something to say, and the messages they repeat."""
    repositories = repository_names(repo_scope, roots)
    located = [(result, _located(result.path, repositories)) for result in results]

    def position(entry: tuple[VerificationResult, tuple[str, str]]) -> SortKey:
        return entry[1]

    cut = page_in_order(located, key=position, request=request)
    # Keyed over every file in page order, using the same message text that the page serves.
    keys = text_keys(
        (issue.code, diagnostic_text(issue.message, roots))
        for result, _where in sorted(located, key=position) for issue in result.issues
    )
    rows = [_row(result, where, roots) for result, where in cut.items]
    issues = [issue for row in rows for issue in row.get("issues", [])]
    messages, slimmed = state_once(issues, family="code", field="message", keys=keys)
    remaining = iter(slimmed)
    items = [{**row, "issues": [next(remaining) for _ in row.get("issues", [])]} for row in rows]
    body = {**page_body(cut), "items": items}
    return {**body, "messages": messages} if messages else body
