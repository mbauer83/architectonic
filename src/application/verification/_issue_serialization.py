"""Serialization helpers for Issue and VerificationResult to plain dicts."""

from collections.abc import Sequence
from pathlib import Path
from typing import Any

from src.application.repository_confinement import repository_path
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.verification_findings import Issue


def diagnostic_text(text: str, roots: Sequence[Path]) -> str:
    """Remove configured root prefixes from diagnostics that mention paths in prose."""
    prefixes = sorted({str(root) for root in (*roots, *(root.resolve() for root in roots))}, key=len, reverse=True)
    for prefix in prefixes:
        separator = Path(prefix).anchor[-1:] or "/"
        text = text.replace(prefix.rstrip(separator) + separator, "")
    return text


def _served_issue(issue: dict[str, Any], roots: Sequence[Path]) -> dict[str, Any]:
    location = issue.get("location")
    message = issue.get("message")
    return {
        **issue,
        **({"location": repository_path(Path(location), roots)} if isinstance(location, str) and location else {}),
        **({"message": diagnostic_text(message, roots)} if isinstance(message, str) else {}),
    }


def served_write_verification(
    verification: dict[str, Any] | None, roots: Sequence[Path],
) -> dict[str, Any] | None:
    if verification is None:
        return None
    return {
        **verification,
        "issues": [_served_issue(issue, roots) for issue in verification.get("issues", [])],
        **({"path": repository_path(Path(path), roots)} if isinstance(path := verification.get("path"), str) else {}),
    }


def as_issue_dict(issue: Issue, *, roots: Sequence[Path] | None = None) -> dict[str, Any]:
    d: dict[str, Any] = {
        "severity": issue.severity,
        "code": issue.code,
        "message": issue.message,
        "location": issue.location,
    }
    if issue.details is not None:
        d["details"] = dict(issue.details)
    if issue.actions is not None:
        d["actions"] = [dict(a) for a in issue.actions]
    return _served_issue(d, roots) if roots is not None else d


def as_verification_result_dict(result: VerificationResult, *, roots: Sequence[Path] = ()) -> dict[str, Any]:
    return {
        "path": repository_path(result.path, roots),
        "file_type": result.file_type,
        "valid": result.valid,
        "issues": [as_issue_dict(i, roots=roots) for i in result.issues],
    }
