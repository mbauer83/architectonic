"""File-mechanics for renaming an entity's identity and moving its outgoing files."""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

from src.application.document_links import relocated_links
from src.application.repo_path_helpers import all_model_roots, diagram_source_root, docs_root
from src.application.repository_confinement import is_within
from src.domain.artifact_id import full_ids_with_stem, stable_id
from src.domain.repository.repo_layout import RENDERED
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file
from src.infrastructure.write.artifact_write.staged_workspace import live_root_for, overlay_paths


def _sources_linking_by_path(repo_root: Path) -> Iterator[Path]:
    """Every authored file whose prose addresses other files by relative path.

    Documents, and diagrams whose notation is markdown: a matrix body is a table of links to the
    elements it relates, which the unresolvable-link rule already reads. Only documents were listed
    here, so re-homing an entity left every matrix citing it pointing at nothing. Listed through
    the overlay for the same reason the referrers are.
    """
    yield from overlay_paths(docs_root(repo_root), ("*.md",))
    yield from _diagram_sources(repo_root, ("*.md",))


def rewrite_document_links_for_moved_artifact(
    *, repo_root: Path, old_path: Path, new_path: Path
) -> list[Path]:
    """Rewrite markdown-body relative links that point at an artifact's old path.

    Best-effort, mirroring the referrer rewrites for connection sidecars: a move — a rename or a
    group re-home — changes the file's location, and nothing else updates a hand-authored
    `[label](../../old/path.md)` link elsewhere in the repository.

    Keyed on paths, not on ids or artifact kind, so it serves an entity, a diagram, a document and
    a rendered image alike. It was called only for entities for a while, which is how renaming a
    diagram came to break every document citing it, silently — a document link resolves or it does
    not, and nothing reported that it no longer did.

    The link itself is read by `relocated_links`, the one reading of what a link addresses. The
    moved artifact's *own* links are the mover's to carry across, through the same function.
    """
    changed: list[Path] = []
    for source_path in _sources_linking_by_path(repo_root):
        text = source_path.read_text(encoding="utf-8")
        new_text = relocated_links(
            text, read_from=source_path.parent, written_to=source_path.parent, moves={old_path: new_path},
        )
        if new_text != text:
            write_file(source_path, new_text)
            changed.append(source_path)
    return changed


def rename_entity_via_m4(
    *,
    entity_file: Path,
    target_entity_file: Path,
    new_content: str,
    repo_root: Path,
    artifact_id: str,
    effective_artifact_id: str,
    rebuild_index: Callable[[], None],
    on_boundary: Callable[[str], None] | None = None,
) -> list[Path]:
    """Commit an entity rename, its sidecar, AND every referring sidecar atomically via M4.

    Manifest: create new entity, create new sidecar, delete old entity, delete old sidecar,
    replace each outgoing file that references this entity.

    The referrer rewrites belong in this transaction rather than after it. Renaming is the
    only operation that invalidates a referrer's slug, so a rewrite that can be skipped —
    by a crash, an exception, or an early return — leaves the repository in a state nothing
    else repairs, and the drift is silent because the reference still resolves. Committing
    them together makes "the entity was renamed" and "its referrers name the new slug" a
    single fact.

    Returns [old_entity, new_entity, old_sidecar, new_sidecar, *referrers].
    """
    from src.infrastructure.write.artifact_write.file_transaction import (
        FileChange,
        commit_file_changes,
    )

    old_sidecar = entity_file.with_suffix(".outgoing.md")
    new_sidecar = target_entity_file.with_suffix(".outgoing.md")
    sidecar_content = old_sidecar.read_text(encoding="utf-8").replace(artifact_id, effective_artifact_id)

    # Planned before anything is staged, so a read failure aborts before any change lands.
    # The entity's own sidecar is excluded — it is already moving as part of this manifest.
    referrer_plan = plan_referrer_rewrites(
        repo_root=repo_root, new_artifact_id=effective_artifact_id, exclude_path=old_sidecar,
    )
    referrer_paths = sorted(referrer_plan)

    changes = [
        FileChange(path=target_entity_file, content=new_content),
        FileChange(path=entity_file, content=None),
        FileChange(path=new_sidecar, content=sidecar_content),
        FileChange(path=old_sidecar, content=None),
        *(FileChange(path=p, content=referrer_plan[p]) for p in referrer_paths),
    ]
    commit_file_changes(
        repo_root=repo_root, changes=changes, rebuild_index=rebuild_index,
        label="rename", on_boundary=on_boundary,
    )
    return [entity_file, target_entity_file, old_sidecar, new_sidecar, *referrer_paths]


def plan_referrer_rewrites(
    *,
    repo_root: Path,
    new_artifact_id: str,
    exclude_path: Path | None = None,
) -> dict[Path, str]:
    """Files referencing this entity under ANY slug, with their rewritten content.

    Covers both kinds of referrer: connection sidecars, which name the entity as a
    connection endpoint, and diagram sources, which name it in ``entity-ids-used`` and in
    composite connection ids. Both resolve leniently, so a stale slug in either is invisible
    at read time and only shows up as a reference no reader can interpret. Rendered output
    is excluded — it is regenerated from these sources.

    Matching is on the ``PREFIX@epoch.random`` stem rather than on the id the entity is
    being renamed *from*. Matching the old full id makes drift permanent: a referrer that
    was missed once holds some third slug, so no later rename can find it again, and the
    reference is stuck naming a title the entity has not had for a long time. Keyed on the
    stem, every referrer is found and healed no matter how stale it is.

    Returns a plan rather than writing, so the caller can commit these in the same M4
    transaction as the rename itself.
    """
    pattern = full_ids_with_stem(stable_id(new_artifact_id))
    plan: dict[Path, str] = {}
    for referrer_path in _referrer_sources(repo_root):
        if exclude_path is not None and referrer_path == exclude_path:
            continue
        text = referrer_path.read_text(encoding="utf-8")
        rewritten = pattern.sub(new_artifact_id, text)
        if rewritten != text:
            plan[referrer_path] = rewritten
    return plan


def _referrer_sources(repo_root: Path) -> Iterator[Path]:
    """Every authored file that can name an entity by id: sidecars and diagram sources.

    Enumerated through `overlay_paths`, not `rglob`: inside a batch transaction the repository is a
    copy-on-write staging tree that lists only what has already been written, so a raw glob found no
    referrers at all and a batched rename left every one of them naming the old slug.
    """
    for model_root in _model_roots_for_enumeration(repo_root):
        yield from overlay_paths(model_root, ("*.outgoing.md",))
    yield from _diagram_sources(repo_root, ("*.puml", "*.md"))


def _diagram_sources(repo_root: Path, patterns: tuple[str, ...]) -> Iterator[Path]:
    """Authored diagram sources matching *patterns*; rendered output is regenerated from them."""
    diagram_root = diagram_source_root(repo_root)
    rendered = diagram_root.parent / RENDERED
    for path in overlay_paths(diagram_root, patterns):
        if not is_within(path, rendered):
            yield path


def _model_roots_for_enumeration(repo_root: Path) -> list[Path]:
    """Model roots to walk, including ones the staging tree has not materialized yet.

    `all_model_roots` returns existing directories only, which inside a staged transaction means
    almost none of them — the same emptiness that hid the referrers.
    """
    roots = list(all_model_roots(repo_root))
    live_root = live_root_for(repo_root)
    if live_root is None:
        return roots
    known = {path.resolve() for path in roots}
    for live_model_root in all_model_roots(live_root):
        staged = repo_root / live_model_root.relative_to(live_root)
        if staged.resolve() not in known:
            roots.append(staged)
    return roots


def apply_referrer_rewrites(plan: dict[Path, str]) -> list[Path]:
    """Write a referrer plan directly, for the rename path that has no M4 transaction.

    Used only when the renamed entity has no outgoing sidecar of its own: there is no
    manifest to join, so the rewrites are applied here rather than skipped.
    """
    for outgoing_path, content in plan.items():
        write_file(outgoing_path, content)
    return sorted(plan)


# ---------------------------------------------------------------------------
# Legacy helpers kept for the sidecar-less rename path in entity_edit.py
# ---------------------------------------------------------------------------


def rename_entity_identity(
    *,
    entity_file: Path,
    repo_root: Path,
    old_artifact_id: str,
    new_artifact_id: str,
) -> tuple[Path, list[Path]]:
    """Rewrite the entity's own outgoing file and every referrer from old id to new id."""
    new_entity_file = entity_file.with_name(f"{new_artifact_id}.md")

    old_outgoing = entity_file.with_suffix(".outgoing.md")
    new_outgoing = new_entity_file.with_suffix(".outgoing.md")
    changed_paths: list[Path] = []

    if old_outgoing.exists():
        outgoing_text = old_outgoing.read_text(encoding="utf-8").replace(old_artifact_id, new_artifact_id)
        write_file(new_outgoing, outgoing_text)
        if new_outgoing != old_outgoing:
            remove_file(old_outgoing)
        changed_paths.extend([old_outgoing, new_outgoing])

    for model_root in all_model_roots(repo_root):
        for outgoing_path in model_root.rglob("*.outgoing.md"):
            if outgoing_path == new_outgoing:
                continue
            text = outgoing_path.read_text(encoding="utf-8")
            if old_artifact_id not in text:
                continue
            write_file(outgoing_path, text.replace(old_artifact_id, new_artifact_id))
            changed_paths.append(outgoing_path)

    return new_entity_file, changed_paths


def persist_rename(
    *, entity_file: Path, target_entity_file: Path, repo_root: Path, artifact_id: str, effective_artifact_id: str
) -> list[Path]:
    """Move the old entity file's identity to the new id, also relocating outgoing files on a group-move."""
    remove_file(entity_file)
    _, renamed_paths = rename_entity_identity(
        entity_file=entity_file,
        repo_root=repo_root,
        old_artifact_id=artifact_id,
        new_artifact_id=effective_artifact_id,
    )
    if target_entity_file.parent != entity_file.parent:
        for outgoing_src in (
            entity_file.with_suffix(".outgoing.md"),
            entity_file.with_name(f"{effective_artifact_id}.outgoing.md"),
        ):
            if outgoing_src.exists():
                new_outgoing = target_entity_file.with_suffix(".outgoing.md")
                new_outgoing.parent.mkdir(parents=True, exist_ok=True)
                outgoing_src.rename(new_outgoing)
                renamed_paths.extend([outgoing_src, new_outgoing])
                break
    return renamed_paths
