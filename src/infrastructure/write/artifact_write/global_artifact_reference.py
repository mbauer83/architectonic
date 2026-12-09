"""global_artifact_reference.py — Create and look up GAR proxy stubs.

A Global Artifact Reference (GAR) is an automatically-managed stub in the
engagement repo that acts as a transparent proxy for any promoted (enterprise)
artifact: entity, document, or diagram.
GAR proxies may NOT be created or edited through the standard API;
this module is the only authorised creator.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.identifier_allocator import get_default_allocator
from src.application.modeling.artifact_write_formatting import format_entity_markdown
from src.application.modeling.enterprise_reference import (
    GLOBAL_ARTIFACT_ENTITY_TYPE,
    GLOBAL_ARTIFACT_ID,
    GLOBAL_ARTIFACT_KIND,
    GLOBAL_ARTIFACT_REFERENCE_TYPE,
    references_by_target,
)
from src.application.modeling.promotion_provenance import PromotionProvenance, provenance_frontmatter
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.modules.module_types import EntityTypeName
from src.domain.ontology_representation.display_block import render_display_block
from src.infrastructure.write.artifact_write.repository_files import remove_file, write_file
from src.infrastructure.write.artifact_write.single_write import maintaining, published_through_a_transaction

from .boundary import assert_engagement_write_root, modification_stamp
from .types import WriteResult


def find_existing_gar(repo: ArtifactRepository, global_artifact_id: str) -> str | None:
    """Return the artifact_id of an existing GAR for *global_artifact_id*, or None.

    Through `references_by_target`, which is the one reading of "which reference stands for this":
    the comparison used to be spelled here as well, and the two disagreed about a target carrying
    surrounding whitespace — the index bucketed it stripped, this compared it raw, and the duplicate
    check could not see the reference it was looking for.
    """
    found = references_by_target(repo.list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE))
    record = found.get(global_artifact_id)
    return record.artifact_id if record is not None else None


def ensure_global_artifact_reference(
    *,
    engagement_repo: ArtifactRepository,
    engagement_root: Path,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    global_artifact_id: str,
    global_artifact_name: str,
    global_artifact_type: str,  # "entity" | "document" | "diagram"
    global_artifact_entity_type: str | None = None,  # e.g. "capability" for entity GARs
    provenance: PromotionProvenance | None = None,  # what a promotion replaced with this reference
    dry_run: bool = False,
) -> WriteResult:
    """Return (or create) a GAR for *global_artifact_id* in the engagement repo."""
    assert_engagement_write_root(engagement_root)

    existing = find_existing_gar(engagement_repo, global_artifact_id)
    if existing is not None:
        from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415
        from src.infrastructure.write.artifact_write.entity import entity_path  # noqa: PLC0415

        gar_info = get_module_registry().get_entity_type(EntityTypeName(GLOBAL_ARTIFACT_REFERENCE_TYPE))
        path = entity_path(engagement_root, gar_info, existing)
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=existing,
            content=None,
            warnings=["GAR already exists"],
            verification=None,
        )

    from src.infrastructure.app_bootstrap import get_module_registry  # noqa: PLC0415

    info = get_module_registry().get_entity_type(EntityTypeName(GLOBAL_ARTIFACT_REFERENCE_TYPE))
    eid = get_default_allocator().allocate(prefix=info.prefix, name_hint=global_artifact_name)
    from src.infrastructure.write.artifact_write.entity import (  # noqa: PLC0415
        _alias_for,
        entity_path,
    )

    path = entity_path(engagement_root, info, eid)
    alias = _alias_for(info, eid)

    content = format_entity_markdown(
        artifact_id=eid,
        artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE,
        name=global_artifact_name,
        version="0.1.0",
        status="active",
        last_updated=modification_stamp(),
        summary=f"Engagement-repo proxy for promoted {global_artifact_type} `{global_artifact_id}`.",
        properties=None,
        notes=None,
        display_section_id="archimate",
        display_content=render_display_block(global_artifact_name, alias),
        extra_frontmatter={
            GLOBAL_ARTIFACT_ID: global_artifact_id,
            GLOBAL_ARTIFACT_KIND: global_artifact_type,
            **({GLOBAL_ARTIFACT_ENTITY_TYPE: global_artifact_entity_type} if global_artifact_entity_type else {}),
            **(provenance_frontmatter(provenance) if provenance is not None else {}),
        },
    )

    if dry_run:
        return WriteResult(
            wrote=False,
            path=path,
            artifact_id=eid,
            content=content,
            warnings=[],
            verification=None,
        )

    return _reference_written(
        repo_root=engagement_root, verifier=verifier, clear_repo_caches=clear_repo_caches,
        relative=path.relative_to(engagement_root), content=content, artifact_id=eid, dry_run=False,
    )


@published_through_a_transaction
def _reference_written(
    *, repo_root: Path, verifier: ArtifactVerifier, clear_repo_caches: Callable[[Path], None],
    relative: Path, content: str, artifact_id: str, dry_run: bool,
) -> WriteResult:
    """Write the reference's file and verify it, in a transaction like any single write.

    Reported as maintenance. A reference is made because a write here named an artifact the enterprise
    owns: it stands for that artifact so the write has something of this repository to name. It is not
    what the writer asked to change, and it carries nothing but the id, name and type of what it stands
    for — so it is not held to the space of whoever's write needed it.
    """
    path = repo_root / relative
    path.parent.mkdir(parents=True, exist_ok=True)
    write_file(path, content)

    res = verifier.verify_entity_file(path)
    if not res.valid:
        remove_file(path, missing_ok=True)
        return WriteResult(
            wrote=False, path=path, artifact_id=artifact_id, content=content, warnings=[],
            verification={
                "valid": False,
                "issues": [{"severity": i.severity, "code": i.code, "message": i.message} for i in res.issues],
            },
        )

    with maintaining():
        clear_repo_caches(path)
    return WriteResult(
        wrote=True, path=path, artifact_id=artifact_id, content=None, warnings=[],
        verification={"valid": True, "issues": []},
    )


def build_gar_map(engagement_repo: ArtifactRepository) -> dict[str, str]:
    """Return {gar_artifact_id: global_artifact_id} for all GARs in the engagement repo."""
    result: dict[str, str] = {}
    for rec in engagement_repo.list_entities(artifact_type=GLOBAL_ARTIFACT_REFERENCE_TYPE):
        gaid = rec.extra.get(GLOBAL_ARTIFACT_ID)
        if isinstance(gaid, str) and gaid:
            result[rec.artifact_id] = gaid
    return result
