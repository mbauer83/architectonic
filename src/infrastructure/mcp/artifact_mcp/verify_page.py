"""One page of what a verification found, as `artifact_verify` answers it.

**The page is of findings, not of files.** A pass finds a result per file, and what grows is what the
files have to say: one diagram recording two dozen entities it does not draw is two dozen findings,
and a page of files held all of them however small the page was asked to be — a page of one file
answered 50 KB against a budget of 32. So a row is one finding, named by the file it is about (the
repository it is in, then its path inside it — an absolute path is machine-local and was most of a
row's bytes), and `limit` and `cursor` count findings. A file nothing verified, with nothing said
about it, is a row of its own, so it is not lost between two findings.

**Advice follows every error and warning.** It never makes a file invalid and may be a deliberate
choice, so no page mixes it among what is wrong: the rows of severity `advice` are the last of the
walk.

A verifier's message is a template per code, so a page's findings state each message once, in
`messages`, and a finding names its message by `message_key` — the same shape the assurance
verification answers, keyed over the whole collection so a sentence keys the same on every page. The
table holds only the sentences its own page names, so it is bounded by the page as the rows are.

One file's own report is the same page over that file alone (`file_issues_page`): its `issues`, cut by
`limit` and continued by `cursor`, each with its message in place.

`detail` decides how much of a finding's `details` it carries. Most name a subject in a few ids and
are stated on every answer. A picture rule's list every place it found, where its message names the
first few, and grow with the picture: the summary leaves out details over `DETAILS_BYTES_IN_SUMMARY`
and says how large they are (`details_omitted_bytes`), which keeps a row's size its message's.
"""

from __future__ import annotations

import json
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from src.application.repository_confinement import canonical, holding_root, repository_path
from src.application.response_contract import Detail
from src.application.response_shaping import page_body, state_once, text_keys
from src.application.verification._issue_serialization import diagnostic_text
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.paging import PageRequest, SortKey, page_in_order
from src.domain.verification_findings import Issue
from src.infrastructure.mcp.artifact_mcp.formatting import as_issue_dict

#: Which repository each resolved root is, in the order `resolve_repo_roots` answers them.
_REPOSITORIES: dict[str, tuple[str, ...]] = {
    "both": ("engagement", "enterprise"),
    "engagement": ("engagement",),
    "enterprise": ("enterprise",),
}

#: The most a finding's `details` may take in a summary; larger ones are read with `detail='full'`.
DETAILS_BYTES_IN_SUMMARY = 1024

#: Where a finding sits in the walk: what is wrong first, then what may be deliberate.
_WRONG, _ADVICE = "0", "1"


def repository_names(repo_scope: str, roots: Sequence[Path]) -> dict[Path, str]:
    names = _REPOSITORIES[repo_scope]
    return {canonical(root): names[index] for index, root in enumerate(roots)}


def _located(path: Path, repositories: dict[Path, str]) -> tuple[str, str]:
    """The repository a file is in and its path inside that repository."""
    holder = holding_root(path, repositories)
    repository = repositories[holder] if holder is not None else "elsewhere"
    return repository, repository_path(path, (holder,) if holder is not None else ())


@dataclass(frozen=True)
class _Finding:
    """One thing said about one file — or, with no `issue`, that nothing verified the file."""

    section: str
    where: tuple[str, str]
    result: VerificationResult
    ordinal: int
    issue: Issue | None

    @property
    def position(self) -> SortKey:
        return (self.section, *self.where, f"{self.ordinal:06d}")


def _served_issue(issue: Issue, roots: Sequence[Path], detail: Detail) -> dict[str, Any]:
    served = as_issue_dict(issue, roots=roots)
    size = len(json.dumps(served.get("details"), ensure_ascii=False).encode()) if "details" in served else 0
    if detail == "full" or size <= DETAILS_BYTES_IN_SUMMARY:
        return served
    return {key: value for key, value in served.items() if key != "details"} | {"details_omitted_bytes": size}


def _row(finding: _Finding, roots: Sequence[Path], detail: Detail) -> dict[str, Any]:
    repository, path = finding.where
    file_row: dict[str, Any] = {"repository": repository, "path": path, "file_type": finding.result.file_type}
    if finding.result.outcome != "verified":
        file_row["outcome"] = finding.result.outcome
    if finding.issue is None:
        return file_row
    said = _served_issue(finding.issue, roots, detail)
    # A finding about its file as a whole is located by the row's own path; only a narrower or other
    # place is worth stating again.
    return file_row | {key: value for key, value in said.items() if key != "location" or value != path}


def _findings(
    results: Iterable[VerificationResult], section: str, repositories: dict[Path, str],
) -> list[_Finding]:
    return [
        _Finding(section, where, result, ordinal, issue)
        for result in results
        for where in (_located(result.path, repositories),)
        for ordinal, issue in (enumerate(result.issues) if result.issues else [(0, None)])
    ]


def findings_page(
    wrong: Sequence[VerificationResult],
    advice: Sequence[VerificationResult],
    *,
    roots: Sequence[Path],
    repo_scope: str,
    request: PageRequest,
    detail: Detail,
) -> dict[str, Any]:
    """The page `request` asks for of what a pass found, and the messages its rows name.

    `wrong` are the files with an error, a warning or no verdict, holding those findings only;
    `advice` the files with advice to list, holding that only.
    """
    repositories = repository_names(repo_scope, roots)
    found = sorted(
        [*_findings(wrong, _WRONG, repositories), *_findings(advice, _ADVICE, repositories)],
        key=lambda finding: finding.position,
    )
    cut = page_in_order(found, key=lambda finding: finding.position, request=request)
    # Keyed over every finding in walk order, using the same message text that the page serves.
    keys = text_keys(
        (finding.issue.code, diagnostic_text(finding.issue.message, roots))
        for finding in found if finding.issue is not None
    )
    messages, rows = state_once(
        [_row(finding, roots, detail) for finding in cut.items], family="code", field="message", keys=keys,
    )
    body = {**page_body(cut), "items": rows}
    return {**body, "messages": messages} if messages else body


def file_issues_page(
    result: VerificationResult, *, roots: Sequence[Path], request: PageRequest, detail: Detail,
) -> dict[str, Any]:
    """The page `request` asks for of one file's own findings, under `issues`, in the order found."""
    numbered = list(enumerate(result.issues))
    cut = page_in_order(numbered, key=lambda entry: (f"{entry[0]:06d}",), request=request)
    return {
        "issues": [_served_issue(issue, roots, detail) for _ordinal, issue in cut.items],
        "next_cursor": cut.next_cursor,
        "total": cut.total,
    }
