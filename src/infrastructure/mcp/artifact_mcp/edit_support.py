"""What every MCP edit tool resolves before it writes and does after: the repository it edits, the registry
and verifier of it, and the answer of an authoritative write.

Below the tools that edit (`edit_tools`), the one that edits a diagram (`diagram_edit_tool`) and the ones
that delete (`delete_tools`), which each asked the first of them for these.
"""

from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.mcp.artifact_mcp.context import (
    registry_cached,
    repo_cached,
    resolve_repo_roots,
    roots_key,
    verifier_for,
)
from src.infrastructure.mcp.artifact_mcp.write._common import _out
from src.infrastructure.write import artifact_write_ops


def _roots_for(repo_root: str | None) -> list[Path]:
    return resolve_repo_roots(
        repo_scope="engagement",
        repo_root=repo_root,
        repo_preset=None,
        enterprise_root=None,
    )


def _resolve(repo_root: str | None, *, need_registry: bool) -> tuple[Path, ArtifactRegistry | None, ArtifactVerifier]:
    roots = _roots_for(repo_root)
    key = roots_key(roots)
    registry = registry_cached(key) if need_registry else None
    verifier = verifier_for(key, include_registry=need_registry)
    return roots[0], registry, verifier


def served_repository(repo_root: str | None) -> "ArtifactRepository":
    """Where an edit of enterprise-owned content records its change instead of writing.

    An edit that lands on a global artifact reference has nowhere to write, and is recorded as a
    change against what the reference stands for. Recording one means reading what is already
    pending, which is what the repository is for — without it the write path can only refuse, which
    is what every edit tool did until this was passed.
    """
    return repo_cached(roots_key(_roots_for(repo_root)))


def _require_registry(registry: ArtifactRegistry | None) -> ArtifactRegistry:
    if registry is None:
        raise RuntimeError("Registry is required for this operation")
    return registry


def _finalize_authoritative_write(
    dry_run: bool,
    result: artifact_write_ops.WriteResult,
    mutation_context,
) -> dict[str, object]:
    if result.wrote and not dry_run:
        mutation_context.finalize()
    return _out(result, roots=mutation_context.repo_roots, dry_run=dry_run)
