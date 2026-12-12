"""Shared imports and helpers for MCP write submodules."""

import difflib
from collections.abc import Sequence
from pathlib import Path

from src.application.repository_confinement import repository_path
from src.application.verification._issue_serialization import diagnostic_texts, served_write_verification
from src.infrastructure.mcp.artifact_mcp.context import (
    RepoPreset,
    authoritative_callbacks_for,
    clear_caches_for_repo,
    mutation_context_for,
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.write import artifact_write_ops

__all__ = [
    "DiagramConnectionInferenceMode",
    "RepoPreset",
    "WriteRepoScope",
    "_out",
    "also_said",
    "preview",
    "authoritative_callbacks_for",
    "artifact_write_ops",
    "clear_caches_for_repo",
    "mutation_context_for",
    "registry_cached",
    "repo_cached",
    "resolve_repo_roots",
    "roots_key",
    "verifier_for",
]

WriteRepoScope = artifact_write_ops.WriteRepoScope
DiagramConnectionInferenceMode = artifact_write_ops.DiagramConnectionInferenceMode


def _out(
    result: artifact_write_ops.WriteResult, *,
    roots: Sequence[Path], dry_run: bool, include_content: bool | None = None,
) -> dict[str, object]:
    out: dict[str, object] = {
        "dry_run": dry_run,
        "wrote": bool(result.wrote),
        "path": repository_path(result.path, roots),
        "artifact_id": result.artifact_id,
        "verification": served_write_verification(result.verification, roots),
    }
    show_content = dry_run if include_content is None else include_content
    if show_content and result.content is not None:
        if include_content is None and result.content_is_the_file:
            stored = result.path.read_text(encoding="utf-8") if result.path.is_file() else None
            out.update(preview(result.content, stored, label=str(out["path"])))
        else:
            out["content"] = result.content
    if result.warnings:
        out["warnings"] = diagnostic_texts(result.warnings, roots)
    return out


def also_said(
    out: dict[str, object], *, before: Sequence[str] = (), after: Sequence[str] = (), roots: Sequence[Path],
) -> dict[str, object]:
    """`out` with what the tool itself has to say around the warnings of the write it made — a proxy it
    created first, a part it removed besides — told as the write's own are (`diagnostic_texts`)."""
    if not before and not after:
        return out
    held = out.get("warnings")
    said = [*before, *(held if isinstance(held, list) else []), *after]
    return {**out, "warnings": diagnostic_texts(said, roots)}


def preview(written: str, stored: str | None, *, label: str) -> dict[str, str]:
    """What a dry run shows of one file: the whole of a new file, and the change to one that exists.

    A unified diff against the stored text, empty where the write would change nothing. The whole
    file of an edit buried the one line it changed, and a caller comparing it by eye was doing what
    a diff does.
    """
    if stored is None:
        return {"content": written}
    return {"diff": "".join(difflib.unified_diff(
        stored.splitlines(keepends=True), written.splitlines(keepends=True),
        fromfile=f"a/{label}", tofile=f"b/{label}",
    ))}
