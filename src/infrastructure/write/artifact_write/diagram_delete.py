"""Diagram deletion operations."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.application.candidate_repository import CandidateRepository
from src.application.repo_path_helpers import RENDERED_SUFFIXES, rendered_dir_for_diagram
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.application.verification.artifact_verifier_parsing import parse_frontmatter_from_path
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS, RENDERED
from src.domain.artifact_id import stable_id
from src.infrastructure.write.artifact_write.named_diagram import is_a_diagram_its_writer_cannot_read
from src.infrastructure.write.artifact_write.repository_files import remove_file
from src.infrastructure.write.artifact_write.single_write import (
    as_the_writer_reads,
    published_through_a_transaction,
)
from src.infrastructure.write.artifact_write.staged_workspace import overlay_paths

from .boundary import assert_engagement_write_root
from .types import WriteResult


def _verification(path: Path) -> dict[str, object]:
    return {
        "path": str(path),
        "file_type": "diagram",
        "valid": True,
        "issues": [],
    }


def find_diagram_file(repo_root: Path, artifact_id: str) -> Path | None:
    """Locate a diagram by its own id, scanning disk directly (no registry required).

    ``delete_diagram`` may run without a registry, unlike ``resolve_diagram_source_path``,
    so it cannot rely on ``find_file_by_id``'s canonicalization — an exact match wins;
    otherwise a short (rename-stable) id is accepted if exactly one file matches it
    (ambiguous short ids report not-found, same fail-safe convention as
    ``_MemStore.canonical_id``).
    """
    diagrams_root = repo_root / DIAGRAM_CATALOG / DIAGRAMS
    short = stable_id(artifact_id)
    short_matches: list[Path] = []
    for suffix in ("*.puml", "*.md"):
        for path in sorted(overlay_paths(diagrams_root, (suffix,))):
            if path.parent.name == RENDERED:
                continue
            fm = parse_frontmatter_from_path(path) or {}
            found_id = str(fm.get("artifact-id", ""))
            if is_a_diagram_its_writer_cannot_read(repo_root, path):
                continue  # not found, as one that does not exist is not
            if found_id == artifact_id:
                return path
            if found_id and stable_id(found_id) == short:
                short_matches.append(path)
    return short_matches[0] if len(short_matches) == 1 else None


def _rendered_paths(diagram_path: Path, repo_root: Path) -> list[Path]:
    """Every rendered output belonging to *diagram_path*.

    The directory comes from ``rendered_dir_for_diagram`` rather than being derived
    here: a diagram in a collection renders to ``rendered/<collection>/``, and the
    sibling-of-the-source form this once computed only ever named the flat legacy
    layout — so deleting a collection's diagram left its images behind.
    """
    rendered_dir = rendered_dir_for_diagram(diagram_path, repo_root)
    stem = diagram_path.stem
    # A pre-collection render is named for the slug alone; both spellings are claimed.
    parts = stem.split(".", 2)
    names = {stem} | ({parts[2]} if len(parts) >= 3 else set())
    return [rendered_dir / f"{name}{suffix}" for name in sorted(names) for suffix in RENDERED_SUFFIXES]


def _delete_diagram_core(
    *,
    repo_root: Path,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    dry_run: bool,
    verifier: ArtifactVerifier | None = None,
    committed_repo: CandidateRepository | None = None,
) -> WriteResult:
    diagram_path = None
    named_in = as_the_writer_reads(verifier.registry) if verifier is not None else None
    if named_in is not None:
        diagram_path = named_in.find_file_by_id(artifact_id)
    if diagram_path is None:
        diagram_path = find_diagram_file(repo_root, artifact_id)
    if diagram_path is None:
        raise ValueError(f"Diagram '{artifact_id}' not found in repo '{repo_root}'")

    rendered = [path for path in _rendered_paths(diagram_path, repo_root) if path.exists()]
    warnings = [f"Will delete rendered artifact: {path.name}" for path in rendered]

    # E334 pre-flight: block deletion if hosted classifiers are still referenced by other diagrams.
    if committed_repo is not None and verifier is not None:
        from src.application.candidate_repository import candidate_with  # noqa: PLC0415
        from src.application.verification._verifier_contribution_runner import (  # noqa: PLC0415
            held_record_scopes_from_catalogs,
            run_repository_contributions,
        )
        _catalogs = getattr(verifier, "_catalogs", None)
        _scopes = held_record_scopes_from_catalogs(_catalogs) if _catalogs is not None else {}
        _cand = candidate_with(committed_repo, deleted_ids=frozenset([artifact_id]), record_scopes=_scopes)
        _rr = run_repository_contributions(
            candidate=_cand, committed=committed_repo, runtime_catalogs=_catalogs, repo_path=repo_root,
        )
        if _rr is not None and not _rr.valid:
            return WriteResult(
                wrote=False, path=diagram_path, artifact_id=artifact_id,
                content=None, warnings=warnings,
                verification={
                    "path": str(diagram_path), "file_type": "diagram", "valid": False,
                    "issues": [
                        {"severity": i.severity, "code": i.code, "message": i.message, "location": i.location}
                        for i in _rr.issues
                    ],
                },
            )

    if dry_run:
        preview = "\n".join(
            [
                f"Would delete diagram: {diagram_path}",
                *(f"Would delete rendered artifact: {path}" for path in rendered),
            ]
        )
        return WriteResult(
            wrote=False,
            path=diagram_path,
            artifact_id=artifact_id,
            content=preview,
            warnings=warnings,
            content_is_the_file=False,
            verification=_verification(diagram_path),
        )

    remove_file(diagram_path, missing_ok=False)
    for path in rendered:
        remove_file(path, missing_ok=True)
    clear_repo_caches(diagram_path)
    return WriteResult(
        wrote=True,
        path=diagram_path,
        artifact_id=artifact_id,
        content=None,
        warnings=warnings,
        verification=_verification(diagram_path),
    )


@published_through_a_transaction
def delete_diagram(
    *,
    repo_root: Path,
    clear_repo_caches: Callable[[Path], None],
    artifact_id: str,
    dry_run: bool,
    verifier: ArtifactVerifier | None = None,
    committed_repo: CandidateRepository | None = None,
) -> WriteResult:
    assert_engagement_write_root(repo_root)
    return _delete_diagram_core(
        repo_root=repo_root,
        clear_repo_caches=clear_repo_caches,
        artifact_id=artifact_id,
        dry_run=dry_run,
        verifier=verifier,
        committed_repo=committed_repo,
    )
