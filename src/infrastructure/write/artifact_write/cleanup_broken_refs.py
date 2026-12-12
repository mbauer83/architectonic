"""cleanup_broken_refs — find and remove broken global-entity-reference proxies.

A GRF becomes broken when the enterprise entity it points to no longer exists
(e.g. the entity was renamed or deleted in the enterprise repo without updating
the engagement repo).

This tool:
1. Scans all GRFs in the engagement repo
2. Checks whether each referenced enterprise entity still exists
3. For each broken GRF: removes connections that point to it or that it owns,
   then deletes the reference itself

A reference to a promotion a reviewer rejected reads as broken — the enterprise will not hold the artifact —
and is not: while the decision record of the rejection is held, the promotion can be taken back — whether its
notice is still shown, dismissed or expired — and the reference and the relations that name it are what it is
taken back from. Those references are named in the report (`awaiting_take_back`), each with where the artifact
is restored from, and left as they are; the caller says which they are (`change_notice_store.awaiting_take_back`).

dry_run=True (default) reports every removal without touching any files.

Entry points, each over `cleanup_broken_refs`; REST and MCP answer with `cleanup_answer`:
  - CLI:  uv run python -m src.infrastructure.write.artifact_write.cleanup_broken_refs
          [--repo-root ...] [--enterprise-root ...] [--execute]
  - REST: POST /api/connections/cleanup-broken-refs  (the GUI's Clean up broken references)
  - MCP:  artifact_cleanup_broken_references
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import asdict, dataclass, field
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.modeling.enterprise_reference import (
    GLOBAL_ARTIFACT_ID,
    GLOBAL_ARTIFACT_KIND,
    GLOBAL_ARTIFACT_REFERENCE_TYPE,
)
from src.application.repository_confinement import repository_path
from src.application.verification._verifier_rules_grf import enterprise_artifact_ids
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.domain.artifact_id import stable_id
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.domain.repository.artifact_location import artifact_kind, source_globs
from src.domain.repository.connection_declaration import connection_sections
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.repository.repo_layout import OUTGOING_SUFFIX
from src.infrastructure.artifact_index import combined_artifact_index, shared_artifact_index
from src.infrastructure.git.git_repository_state import standing_against_upstream
from src.infrastructure.write.artifact_write.promotion_take_back import AwaitingTakeBack
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file_atomically

_CONNECTION = artifact_kind("connection")
#: What a reference may stand for.
_KINDS = ("entity", "document", "diagram")


@dataclass
class CleanupAction:
    kind: str  # "remove_connection" | "delete_outgoing" | "delete_grf"
    path: str
    detail: str  # human-readable description


@dataclass
class CleanupReport:
    broken_grfs: list[str] = field(default_factory=list)
    #: References left alone because a rejected promotion can still be taken back from them, each with the
    #: notice its take-back is offered on, whether that notice is still shown, and where it restores from.
    awaiting_take_back: list[dict[str, object]] = field(default_factory=list)
    actions: list[CleanupAction] = field(default_factory=list)
    executed: bool = False
    errors: list[str] = field(default_factory=list)
    #: Commits the enterprise checkout's branch is behind its remote, as last fetched; None where it tracks none.
    enterprise_behind: int | None = None


class EnterpriseCheckoutBehind(ValueError):
    """A cleanup refused because the enterprise checkout it reads is behind its remote: a reference to what only
    the remote holds reads as broken there, and the cleanup would delete it."""

    def __init__(self, behind: int) -> None:
        self.behind = behind
        commits = "commit" if behind == 1 else "commits"
        super().__init__(
            f"The enterprise checkout is {behind} {commits} behind its remote, so a reference to what only the "
            "remote holds reads as broken here and would be deleted. Cleanup refuses: update the enterprise copy "
            "first."
        )


def find_broken_grfs(
    engagement_repo: ArtifactRepository,
    engagement_root: Path,
    registry: ArtifactRegistry,
) -> list[tuple[str, Path]]:
    """Return [(grf_artifact_id, grf_path)] for GRFs that resolve to nothing the enterprise holds: an entity, a
    document or a diagram, read as the verifier reads it (`enterprise_artifact_ids`) from `registry`."""
    held = {kind: enterprise_artifact_ids(registry, kind) for kind in _KINDS}

    def kind_of(rec: EntityRecord) -> str:
        return str(rec.extra.get(GLOBAL_ARTIFACT_KIND, "entity"))

    references = engagement_repo.list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE)
    return [
        (rec.artifact_id, rec.path) for rec in references
        if not _resolves(rec.extra.get(GLOBAL_ARTIFACT_ID), held.get(kind_of(rec)))
    ]


def _resolves(stands_for: object, held: frozenset[str] | None) -> bool:
    return isinstance(stands_for, str) and bool(stands_for) and held is not None and stable_id(stands_for) in held


@dataclass(frozen=True)
class _OutgoingEdit:
    path: Path
    original: bytes
    updated: str | None

    def apply(self) -> None:
        if self.path.read_bytes() != self.original:
            raise OSError("the outgoing file changed while cleanup was being planned")
        if self.updated is None:
            remove_file(self.path)
        else:
            write_file_atomically(self.path, self.updated)


def _plan_outgoing_edit(
    path: Path, relative_path: str, owner: str | None, broken_ids: set[str], report: CleanupReport,
) -> _OutgoingEdit | None:
    original = path.read_bytes()
    text = original.decode("utf-8")
    reading = read_frontmatter(text)
    sections = connection_sections(text, start=reading.end if isinstance(reading, Frontmatter) else 0)
    removed = [section for section in sections if owner is not None or section.declaration.target_id in broken_ids]
    if owner is None and not removed:
        return None

    source = owner or _CONNECTION.file_identity(path)
    for section in removed:
        decl = section.declaration
        report.actions.append(CleanupAction(
            kind="remove_connection",
            path=relative_path,
            detail=f"Remove {decl.conn_type} from {source} to {decl.target_id}",
        ))

    if len(removed) == len(sections):
        report.actions.append(CleanupAction("delete_outgoing", relative_path, f"Delete outgoing file for {source}"))
        return _OutgoingEdit(path, original, None)

    parts: list[str] = []
    cursor = 0
    for section in removed:
        parts.append(text[cursor:section.start])
        cursor = section.end
    parts.append(text[cursor:])
    return _OutgoingEdit(path, original, "".join(parts))


def _prepare_cleanup(
    engagement_root: Path, registry: ArtifactRegistry, awaiting_take_back: Mapping[str, AwaitingTakeBack],
) -> tuple[CleanupReport, list[_OutgoingEdit], list[tuple[str, Path]]]:
    eng_repo = ArtifactRepository(shared_artifact_index(engagement_root), scope=UNRESTRICTED)
    unresolved = find_broken_grfs(eng_repo, engagement_root, registry)
    broken = [(grf_id, path) for grf_id, path in unresolved if grf_id not in awaiting_take_back]
    report = CleanupReport(
        broken_grfs=[grf_id for grf_id, _ in broken],
        awaiting_take_back=[
            {"reference_id": grf_id, **asdict(awaiting_take_back[grf_id])}
            for grf_id, _ in unresolved if grf_id in awaiting_take_back
        ],
    )
    edits: list[_OutgoingEdit] = []
    if not broken:
        return report, edits, broken

    owned = {
        outgoing: grf_id
        for grf_id, path in broken
        if (outgoing := path.with_suffix(OUTGOING_SUFFIX)).is_file()
    }
    outgoing_paths = {
        path for pattern in source_globs(_CONNECTION) for path in engagement_root.glob(pattern)
    }
    broken_ids = set(report.broken_grfs)
    for path in sorted(outgoing_paths | owned.keys()):
        relative_path = repository_path(path, (engagement_root,))
        edit = _plan_outgoing_edit(path, relative_path, owned.get(path), broken_ids, report)
        if edit is not None:
            edits.append(edit)
    for grf_id, path in broken:
        report.actions.append(CleanupAction(
            kind="delete_grf",
            path=repository_path(path, (engagement_root,)),
            detail=f"Delete broken GRF {grf_id}",
        ))
    return report, edits, broken


def plan_cleanup(
    engagement_root: Path, registry: ArtifactRegistry, awaiting_take_back: Mapping[str, AwaitingTakeBack],
) -> CleanupReport:
    """Compute what a cleanup run would do."""
    report, _, _ = _prepare_cleanup(engagement_root, registry, awaiting_take_back)
    return report


def execute_cleanup(
    engagement_root: Path, registry: ArtifactRegistry, awaiting_take_back: Mapping[str, AwaitingTakeBack],
) -> CleanupReport:
    """Apply the file changes and report the relations enumerated in the same plan."""
    report, edits, broken = _prepare_cleanup(engagement_root, registry, awaiting_take_back)
    report.executed = True
    for edit in edits:
        try:
            edit.apply()
        except OSError as exc:
            report.errors.append(f"Error updating {edit.path}: {exc}")
    for _, path in broken:
        try:
            if path.with_suffix(OUTGOING_SUFFIX).exists():
                raise OSError("its outgoing file is still present")
            remove_file(path, missing_ok=True)
        except OSError as exc:
            report.errors.append(f"Error deleting {path}: {exc}")
    return report


def cleanup_broken_refs(
    engagement_root: Path,
    enterprise_root: Path,
    *,
    awaiting_take_back: Mapping[str, AwaitingTakeBack],
    dry_run: bool = True,
) -> CleanupReport:
    """Top-level entry — plan or execute broken-GRF cleanup.

    `awaiting_take_back` is every reference a rejected promotion can still be taken back from, with the notice
    that offers it: stated by the caller, never assumed empty, because leaving one out deletes it.

    Refused while the enterprise checkout is behind its remote (`EnterpriseCheckoutBehind`), its dry run as well:
    a reference to what only the remote holds reads as broken until the checkout is brought up to it. Read as the
    last fetch left the remote; the answer says how far behind that was (`enterprise_behind`, None where the
    checkout tracks no remote)."""
    standing = standing_against_upstream(enterprise_root)
    if standing is not None and standing.behind > 0:
        raise EnterpriseCheckoutBehind(standing.behind)
    index = combined_artifact_index(engagement_root, enterprise_root)
    index.refresh()
    registry = ArtifactRegistry(index)
    report = (plan_cleanup if dry_run else execute_cleanup)(engagement_root, registry, awaiting_take_back)
    report.enterprise_behind = standing.behind if standing is not None else None
    return report


def cleanup_answer(report: CleanupReport, *, dry_run: bool) -> dict[str, object]:
    """The one answer every surface gives: `dry_run` echoed, so a plan is never read as a result."""
    return {
        "dry_run": dry_run,
        "broken_grfs": report.broken_grfs,
        "awaiting_take_back": report.awaiting_take_back,
        "actions": [{"action": a.kind, "path": a.path, "detail": a.detail} for a in report.actions],
        "executed": report.executed,
        "errors": report.errors,
        "enterprise_behind": report.enterprise_behind,
    }


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------


def main(argv: list[str] | None = None) -> None:
    import argparse
    import json
    import sys

    parser = argparse.ArgumentParser(
        prog="arch-cleanup-broken-refs",
        description=(
            "Find and remove broken global-entity-reference proxies in an engagement repo. "
            "Default is dry-run; pass --execute to apply changes."
        ),
    )
    parser.add_argument("--repo-root", default=None, help="Engagement repo root (default: from arch-init)")
    parser.add_argument("--enterprise-root", default=None, help="Enterprise repo root (default: from arch-init)")
    parser.add_argument(
        "--execute",
        action="store_true",
        default=False,
        help="Apply changes (default: dry-run only)",
    )
    parser.add_argument(
        "--json",
        action="store_true",
        default=False,
        help="Output JSON instead of human-readable text",
    )
    args = parser.parse_args(argv)

    from src.infrastructure.workspace.workspace_init import load_init_state

    ws = load_init_state()

    eng_root = (
        Path(args.repo_root)
        if args.repo_root
        else (Path(ws["engagement_root"]) if ws and "engagement_root" in ws else None)
    )
    ent_root = (
        Path(args.enterprise_root)
        if args.enterprise_root
        else (Path(ws["enterprise_root"]) if ws and "enterprise_root" in ws else None)
    )
    if eng_root is None or ent_root is None:
        parser.error("Could not resolve repo roots. Pass --repo-root and --enterprise-root or run arch-init.")

    # The notices are the review flow's, which is built on this package: asked for here, where the command is
    # put together, not by the cleanup itself.
    from src.infrastructure.enterprise_review.change_notice_store import awaiting_take_back_in  # noqa: PLC0415

    try:
        report = cleanup_broken_refs(
            eng_root, ent_root, dry_run=not args.execute,
            awaiting_take_back=awaiting_take_back_in(eng_root, ent_root),
        )
    except EnterpriseCheckoutBehind as refused:
        print(str(refused), file=sys.stderr)
        raise SystemExit(1) from refused

    if args.json:
        import dataclasses

        print(json.dumps(dataclasses.asdict(report), indent=2))
        return

    mode = "DRY RUN" if not args.execute else "EXECUTED"
    print(f"\n=== Broken-reference cleanup [{mode}] ===\n")
    if report.awaiting_take_back:
        print(f"Left alone, a rejected promotion can be taken back from each ({len(report.awaiting_take_back)}):")
        for one in report.awaiting_take_back:
            print(f"  • {one['reference_id']}: restored from {one['restore_from']}")
        print()
    if not report.broken_grfs:
        print("No broken global-entity-references found.")
        return

    print(f"Broken GRFs ({len(report.broken_grfs)}):")
    for g in report.broken_grfs:
        print(f"  • {g}")

    print(f"\nActions ({len(report.actions)}):")
    for a in report.actions:
        verb = "Would" if not args.execute else "Did"
        print(f"  [{a.kind}] {a.path}")
        print(f"          {verb}: {a.detail}")

    if report.errors:
        print(f"\nErrors ({len(report.errors)}):")
        for e in report.errors:
            print(f"  ✗ {e}")
    elif args.execute:
        print("\nCompleted successfully.")


if __name__ == "__main__":
    main()
