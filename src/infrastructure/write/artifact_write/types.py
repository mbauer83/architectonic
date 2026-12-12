from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from src.application.verification._issue_serialization import diagnostic_texts


@dataclass(frozen=True)
class WriteResult:
    wrote: bool
    path: Path
    artifact_id: str
    content: str | None
    warnings: list[str]
    verification: dict[str, Any] | None
    content_is_the_file: bool = True
    """Whether `content` is the text the file would hold. A removal's dry run states its plan there
    instead, which a reader must not compare with the stored file."""

    @property
    def error_messages(self) -> list[str]:
        """What the verification refused, one message per error; empty when it refused nothing."""
        issues = (self.verification or {}).get("issues", [])
        return [str(issue.get("message")) for issue in issues if issue.get("severity") == "error"]

    def refused_because(self, roots: Sequence[Path]) -> str:
        """Why this write was refused, as a caller is told it: each error the verification found, by its code,
        or else what the write warned; empty where it said nothing. Every refusal that quotes a write's words
        says them here, so a path inside one of *roots* is told relative to it and any other not at all."""
        issues = (self.verification or {}).get("issues", [])
        errors = [
            f"{issue.get('code')}: {issue.get('message')}" for issue in issues if issue.get("severity") == "error"
        ]
        return "; ".join(diagnostic_texts(errors or self.warnings, roots))


@dataclass(frozen=True)
class SyncDiagramToModelResult(WriteResult):
    """WriteResult extended with lists of IDs pruned during diagram-to-model sync."""

    removed_entity_ids: list[str] = field(default_factory=list)
    removed_connection_ids: list[str] = field(default_factory=list)
    deleted_diagram: bool = False
    body_kept: bool = False
    """The body was kept as drawn by hand, its references reconciled; ``wrote`` says only that the file changed."""

    @classmethod
    def of(
        cls, written: WriteResult, *, removed_entity_ids: list[str], removed_connection_ids: list[str],
        also_warned: Sequence[str] = (), body_kept: bool = False,
    ) -> "SyncDiagramToModelResult":
        """The refresh that ended in the write *written*, with what it took off the diagram's record and
        anything it has to say beside the write's own warnings. No refresh deletes a diagram."""
        return cls(
            wrote=written.wrote, path=written.path, artifact_id=written.artifact_id, content=written.content,
            warnings=[*written.warnings, *also_warned], verification=written.verification,
            removed_entity_ids=removed_entity_ids, removed_connection_ids=removed_connection_ids,
            body_kept=body_kept,
        )
