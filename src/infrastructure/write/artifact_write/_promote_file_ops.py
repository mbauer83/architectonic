"""Low-level file operations for the promotion workflow."""

from __future__ import annotations

import shutil
from collections.abc import Mapping
from pathlib import Path
from typing import Any, Callable

import yaml  # type: ignore[import-untyped]

from src.application.document_links import iter_markdown_links
from src.application.repo_path_helpers import all_model_roots
from src.config.repo_paths import DOCS
from src.domain.repository.connection_declaration import ConnectionDeclaration, connection_sections
from src.domain.repository.frontmatter import (
    Frontmatter,
    read_frontmatter,
    replace_frontmatter_text,
)
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.atomic_file import prune_empty_parents

TargetResolver = Callable[[str], str | None]

#: What a rewrite calls for each relation it leaves out because its target does not go along. A promotion
#: passes one that raises for a relation its plan did not decide; nothing is left out unasked.
OnLeaving = Callable[[ConnectionDeclaration], None]


def make_target_resolver(
    gar_map: dict[str, str],
    promoted_ids: set[str],
    enterprise_ids: set[str],
    held_as: Mapping[str, str] | None = None,
) -> TargetResolver:
    """How the enterprise repository names a relation's target, or None for one it does not hold: a reference
    by the artifact it stands for, a promoted entity the enterprise already holds (`held_as`) by the
    enterprise's id for it, and an entity promoted or already there by its own."""
    keep_ids = promoted_ids | enterprise_ids
    held = dict(held_as or {})

    def resolve(target_id: str) -> str | None:
        eid = gar_map.get(target_id) or held.get(target_id)
        return eid if eid is not None else (target_id if target_id in keep_ids else None)

    return resolve


def _remap_entity_rel(rel: Path, group_remap: dict[str, str]) -> Path:
    """Rewrite projects/<old_slug>/... to projects/<new_slug>/... if slug is remapped."""
    parts = rel.parts
    if len(parts) >= 2 and parts[0] == "projects" and parts[1] in group_remap:
        return Path("projects") / group_remap[parts[1]] / Path(*parts[2:])
    return rel


def copy_entity(
    eid: str,
    eng_root: Path,
    ent_root: Path,
    registry: Any,
    result: Any,
    copied: list[Path],
    backups: list[Any],
    resolve_target: TargetResolver,
    on_leaving: OnLeaving,
    group_slug_remap: dict[str, str] | None = None,
) -> None:
    src = registry.find_file_by_id(eid)
    if src is None:
        result.verification_errors.append(f"File not found for {eid}")
        return
    rel = src.relative_to(eng_root)
    if group_slug_remap:
        rel = _remap_entity_rel(rel, group_slug_remap)
    dest = ent_root / rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    backups.append((dest, dest.read_bytes() if dest.exists() else None))
    shutil.copy2(src, dest)
    copied.append(dest)
    result.copied_files.append(str(rel))

    outgoing = src.with_suffix(".outgoing.md")
    if outgoing.exists():
        out_rel = outgoing.relative_to(eng_root)
        if group_slug_remap:
            out_rel = _remap_entity_rel(out_rel, group_slug_remap)
        dest_out = ent_root / out_rel
        backups.append((dest_out, dest_out.read_bytes() if dest_out.exists() else None))
        dest_out.parent.mkdir(parents=True, exist_ok=True)
        dest_out.write_text(
            rewrite_outgoing(
                outgoing.read_bytes().decode("utf-8"),
                resolve_target=resolve_target,
                on_leaving=on_leaving,
            ),
            encoding="utf-8",
        )
        copied.append(dest_out)
        result.copied_files.append(str(out_rel))


def _remap_grouped_rel(rel: Path, group_remap: dict[str, str]) -> Path:
    """Rewrite the group directory segment of a docs/ or diagram-catalog/ path —
    a promoted document/diagram must land in its REMAPPED enterprise group directory,
    exactly as `_remap_entity_rel` already does for `projects/<slug>/` entity paths."""
    parts = rel.parts
    if len(parts) >= 3 and parts[0] == "docs" and parts[2] in group_remap:
        return Path(parts[0]) / parts[1] / group_remap[parts[2]] / Path(*parts[3:])
    if len(parts) >= 3 and parts[0] == "diagram-catalog" and parts[1] == "diagrams" and parts[2] in group_remap:
        return Path(parts[0]) / parts[1] / group_remap[parts[2]] / Path(*parts[3:])
    return rel


def copy_simple(
    aid: str,
    eng_root: Path,
    ent_root: Path,
    registry: Any,
    result: Any,
    copied: list[Path],
    backups: list[Any],
    group_remap: dict[str, str] | None = None,
) -> None:
    """Copy a document or diagram file to enterprise, honoring group remapping.

    With a remap, the destination group directory is rewritten AND every relative
    reference into a remapped `projects/<slug>/` directory is rewritten in the copied
    content — otherwise a promoted document's required entity links break the moment
    its linked entities land in a differently named enterprise group."""
    src = registry.find_file_by_id(aid)
    if src is None:
        result.verification_errors.append(f"File not found for {aid}")
        return
    remap = group_remap or {}
    rel = src.relative_to(eng_root)
    dest_rel = _remap_grouped_rel(rel, remap)
    dest = ent_root / dest_rel
    dest.parent.mkdir(parents=True, exist_ok=True)
    backups.append((dest, dest.read_bytes() if dest.exists() else None))
    text = src.read_text(encoding="utf-8")
    rewritten = text
    for old_slug, new_slug in remap.items():
        rewritten = rewritten.replace(f"projects/{old_slug}/", f"projects/{new_slug}/")
    if rewritten != text or dest_rel != rel:
        dest.write_text(rewritten, encoding="utf-8")
    else:
        shutil.copy2(src, dest)
    copied.append(dest)
    result.copied_files.append(str(dest_rel))


def retarget_outgoing_references(old_id: str, new_id: str, eng_root: Path) -> list[tuple[Path, int]]:
    """Retarget an exact relation endpoint throughout the engagement model."""
    updated: list[tuple[Path, int]] = []
    if old_id == new_id:
        return updated
    outgoing_paths = (path for root in all_model_roots(eng_root) for path in root.rglob("*.outgoing.md"))
    for path in outgoing_paths:
        content = path.read_bytes().decode("utf-8")
        reading = read_frontmatter(content)
        start = reading.end if isinstance(reading, Frontmatter) else 0
        matches = [s for s in connection_sections(content, start=start) if s.declaration.target_id == old_id]
        if not matches:
            continue
        parts: list[str] = []
        cursor = 0
        for section in matches:
            parts.extend((content[cursor:section.start], section.format_with_target(content, new_id)))
            cursor = section.end
        parts.append(content[cursor:])
        path.write_bytes("".join(parts).encode("utf-8"))
        updated.append((path, len(matches)))
    return updated


def update_outgoing_references(old_id: str, new_id: str, eng_root: Path, result: Any) -> list[Path]:
    """Retarget every relation to *old_id* at *new_id*, saying so in *result*; answers the files rewritten."""
    updated = retarget_outgoing_references(old_id, new_id, eng_root)
    for path, count in updated:
        result.updated_files.append(f"[ref-updated ×{count}] {path.relative_to(eng_root)}")
    return [path for path, _count in updated]


def update_body_references(old_id: str, eng_root: Path, result: Any) -> None:
    docs_dir = eng_root / DOCS
    if not docs_dir.is_dir():
        return
    for f in docs_dir.rglob("*.md"):
        content = f.read_text(encoding="utf-8")
        if old_id not in content:
            continue
        n = sum(old_id in link.href for link in iter_markdown_links(content))
        if n > 0:
            result.updated_files.append(
                f"[link-stale ×{n}] {f.relative_to(eng_root)} — links to promoted artifact {old_id} may need updating"
            )


def rewrite_outgoing(
    content: str,
    *,
    resolve_target: TargetResolver,
    on_leaving: OnLeaving,
) -> str:
    """The relations file as the enterprise repository holds it: each target named as it is there.

    A relation whose target does not go along is left out, and `on_leaving` is told of it first — the
    caller decides whether that was agreed, and raises where it was not."""
    reading = read_frontmatter(content)
    start = reading.end if isinstance(reading, Frontmatter) else 0
    sections = connection_sections(content, start=start)
    if not sections:
        return content

    out = [content[:sections[0].start]]
    for section in sections:
        resolved = resolve_target(section.declaration.target_id)
        if resolved is None:
            on_leaving(section.declaration)
            continue
        out.append(section.format_with_target(content, resolved))
    return "".join(out)


def rewrite_viewpoint_pin(path: Path, new_version: int) -> None:
    """Patch a promoted diagram/matrix file's ``viewpoint.version`` frontmatter field to
    *new_version* in place (an explicit promotion-time re-pin, D14)."""
    def repinned(frontmatter: dict[str, Any]) -> dict[str, Any] | None:
        viewpoint = frontmatter.get("viewpoint")
        if not isinstance(viewpoint, dict):
            return None
        return {**frontmatter, "viewpoint": {**viewpoint, "version": new_version}}

    rewrite_promoted_frontmatter(path, repinned)


def rewrite_promoted_frontmatter(path: Path, change: Callable[[dict[str, Any]], dict[str, Any] | None]) -> None:
    """Rewrite a promoted file's frontmatter in place with *change*, which answers None to leave it be.

    Every field *change* keeps and the body are preserved verbatim.
    """
    text = path.read_text(encoding="utf-8")
    reading = read_frontmatter(text)
    if not isinstance(reading, Frontmatter):
        return
    frontmatter = change(parse_yaml(reading.text) or {})
    if frontmatter is None:
        return
    dumped = yaml.safe_dump(frontmatter, sort_keys=False)
    if not isinstance(dumped, str):
        raise TypeError("yaml.safe_dump returned non-string output")
    # Replaces the YAML region and leaves both fences as authored, so a file's line endings and any
    # trailing fence whitespace survive a re-pin that is only supposed to change one field.
    path.write_text(replace_frontmatter_text(text, dumped.strip()), encoding="utf-8")


def rollback(
    copied: list[Path], backups: list[tuple[Path, bytes | None]], *, within: Path | None = None,
) -> None:
    """Put back what an act wrote: each backed-up file as it was, each copied file removed. With `within`, a
    directory a removal leaves empty goes too, up to `within` — what the act created, it takes away."""
    removed: list[Path] = []
    for path, original in reversed(backups):
        if original is None:
            if path.exists():
                path.unlink()
                removed.append(path)
        else:
            path.write_bytes(original)
    backed_up = {p for p, _ in backups}
    for f in reversed(copied):
        if f.exists() and f not in backed_up:
            f.unlink()
            removed.append(f)
    if within is not None:
        for path in removed:
            if path.parent.is_dir():
                prune_empty_parents(path.parent, stop_at=within)
