"""Serialization helpers for Issue and VerificationResult to plain dicts."""

from collections.abc import Iterable, Sequence
from dataclasses import asdict
from pathlib import Path
from typing import Any, ClassVar, Protocol

from src.application.repository_confinement import repository_path
from src.application.server_locations import RELATIVE, without_locations
from src.application.verification.artifact_verifier_types import VerificationResult
from src.domain.verification_findings import Issue


def diagnostic_text(text: str, roots: Sequence[Path]) -> str:
    """A diagnostic's prose as a caller is told it: a path inside one of `roots` relative to it, and any other
    absolute path not at all (`server_locations`)."""
    return without_locations(text, dict.fromkeys(roots, RELATIVE))


def diagnostic_texts(texts: Iterable[str], roots: Sequence[Path]) -> list[str]:
    """What an answer carries as its `warnings` (or any list of messages a write or a render said): each as
    `diagnostic_text` tells it. Every surface builds that list here, so a message quoting where the
    deployment keeps a file is told the same way whichever operation relays it."""
    return [diagnostic_text(text, roots) for text in texts]


def said_if_any(text: str | None, roots: Sequence[Path]) -> str | None:
    """One message a result may carry — its `error` — as `diagnostic_text` tells it, or None where it says none."""
    return None if text is None else diagnostic_text(text, roots)


class AnswerSayingWarnings(Protocol):
    """A result answered whole: a dataclass, one of whose fields is what was said while it was made."""

    __dataclass_fields__: ClassVar[dict[str, Any]]

    @property
    def warnings(self) -> Sequence[str]: ...


def told_answer(result: AnswerSayingWarnings, roots: Sequence[Path]) -> dict[str, Any]:
    """A result answered whole, as a caller is told it: its fields, its `warnings` told by `diagnostic_texts`.
    Handed over as `asdict(result)`, the warnings came along as they were said."""
    return {**asdict(result), "warnings": diagnostic_texts(result.warnings, roots)}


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
