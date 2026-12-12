"""Cascade delete for model-project groups.

Two-stage: _cascade_preflight (dry_run=True) → impact report only.
           _cascade_apply   (dry_run=False) → applies, verifies, rolls back on error.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from pathlib import Path

from src.application.repo_path_helpers import all_model_roots, diagram_source_root, docs_root
from src.application.verification._issue_serialization import diagnostic_text
from src.domain.diagrams.recorded_references import grouping_member_ids
from src.domain.repository.artifact_location import model_file_kind
from src.infrastructure.mutation_adapters import run_git
from src.infrastructure.write.artifact_write._cascade_helpers import (
    conn_touches,
    find_broken_links,
    is_puml_customised,
    read_connection_targets,
    read_diagram_frontmatter,
    read_frontmatter_id_name,
    read_source_entity_id,
    remove_from_groups_yaml,
    rollback_cascade,
)
from src.infrastructure.write.artifact_write.verify import collect_verification_errors

# ---------------------------------------------------------------------------
# Preflight
# ---------------------------------------------------------------------------


def _iter_outgoing_files(repo_root: Path) -> Iterator[Path]:
    """Flat iteration over every ``*.outgoing.md`` across all model roots."""
    for model_root in all_model_roots(repo_root):
        yield from sorted(model_root.rglob("*.outgoing.md"))


def _scan_owned(project_dir: Path, repo_root: Path) -> tuple[list[dict], list[dict], set[str], set[Path]]:
    """Catalogue entities and connection files owned by the project directory."""
    owned_entities: list[dict] = []
    owned_connections: list[dict] = []
    owned_entity_ids: set[str] = set()
    owned_paths: set[Path] = set()
    if not project_dir.exists():
        return owned_entities, owned_connections, owned_entity_ids, owned_paths
    for f in sorted(project_dir.rglob("*.md")):
        if model_file_kind(f) == "connection":
            owned_connections.append({"path": str(f.relative_to(repo_root))})
            continue
        fm = read_frontmatter_id_name(f)
        if fm is None:
            continue
        eid, name = fm
        owned_entity_ids.add(eid)
        owned_paths.add(f)
        owned_entities.append({"id": eid, "name": name, "path": str(f.relative_to(repo_root))})
    return owned_entities, owned_connections, owned_entity_ids, owned_paths


def _scan_foreign_connections(repo_root: Path, owned_entity_ids: set[str]) -> list[dict]:
    """Connections whose source is outside the project but whose target is owned."""
    foreign: list[dict] = []
    for f in _iter_outgoing_files(repo_root):
        src_id = read_source_entity_id(f)
        if src_id and src_id in owned_entity_ids:
            continue
        hit = next((tgt for tgt in read_connection_targets(f) if tgt in owned_entity_ids), None)
        if hit is not None:
            foreign.append({"path": str(f.relative_to(repo_root)), "source": src_id or "?", "target": hit})
    return foreign


def _scan_foreign_diagrams(repo_root: Path, owned_entity_ids: set[str]) -> list[dict]:
    """Diagrams referencing owned entities, with the entities/connections each would lose."""
    foreign: list[dict] = []
    src_root = diagram_source_root(repo_root)
    if not src_root.exists():
        return foreign
    for f in sorted(src_root.rglob("*.puml")):
        fm = read_diagram_frontmatter(f)
        if fm is None:
            continue
        ids_used = fm.get("entity-ids-used")
        listed = ids_used if isinstance(ids_used, list) else []
        # A grouping member names an entity exactly as an `entity-ids-used` entry does, and boxes
        # nest to any depth. Reading only the top list is why deleting an entity referenced *only*
        # through a grouping was neither blocked nor reported: the id survived in the file pointing
        # at nothing, with `artifact_verify` reporting 0 errors over the whole repository.
        in_groupings = grouping_member_ids(fm.get("authored-groupings"))
        entities_removed = [
            eid for eid in dict.fromkeys([*listed, *in_groupings]) if eid in owned_entity_ids
        ]
        if not entities_removed:
            continue
        conn_ids_used = fm.get("connection-ids-used")
        conns_removed = [
            cid for cid in (conn_ids_used if isinstance(conn_ids_used, list) else [])
            if conn_touches(cid, owned_entity_ids)
        ]
        has_de = isinstance(fm.get("diagram-entities"), dict)
        foreign.append({
            "id": str(fm.get("artifact-id", "")),
            "name": str(fm.get("name", f.stem)),
            "path": str(f.relative_to(repo_root)),
            "entities_removed": entities_removed,
            "connections_removed": conns_removed,
            "puml_customised": is_puml_customised(f, fm) if has_de else True,
        })
    return foreign


def _scan_blocking_docs(repo_root: Path, owned_paths: set[Path]) -> list[dict]:
    """Documents with links into owned entities — these block apply until resolved."""
    blocking: list[dict] = []
    docs_dir = docs_root(repo_root)
    if not docs_dir.exists():
        return blocking
    for f in sorted(docs_dir.rglob("*.md")):
        broken = find_broken_links(f, owned_paths, repo_root)
        if broken:
            fm_doc = read_frontmatter_id_name(f)
            blocking.append({
                "id": fm_doc[0] if fm_doc else "",
                "title": fm_doc[1] if fm_doc else f.stem,
                "path": str(f.relative_to(repo_root)),
                "broken_links": broken,
            })
    return blocking


def _cascade_preflight(repo_root: Path, project_slug: str) -> dict:
    """Compute full impact of deleting a model-project — no mutations."""
    project_dir = repo_root / "projects" / project_slug / "model"
    owned_entities, owned_connections, owned_entity_ids, owned_paths = _scan_owned(project_dir, repo_root)
    docs_blocking = _scan_blocking_docs(repo_root, owned_paths)
    return {
        "project": project_slug,
        "dry_run": True,
        "owned": {"entities": owned_entities, "connections": owned_connections},
        "foreign": {
            "connections": _scan_foreign_connections(repo_root, owned_entity_ids),
            "diagrams": _scan_foreign_diagrams(repo_root, owned_entity_ids),
            "documents_blocking": docs_blocking,
        },
        "apply_blocked_by": [d["path"] for d in docs_blocking],
    }


# ---------------------------------------------------------------------------
# Apply
# ---------------------------------------------------------------------------


def _reconcile_foreign_diagram(repo_root: Path, drec: dict, warnings: list[str]) -> list[str]:
    """Bring one diagram of another project back into line with a model that lost this project's entities;
    the errors that stop the delete, none where the diagram is settled.

    By the reconcile every deletion uses (`reconcile_diagrams`), so what the diagram states of the entities
    that left — their further drawings, labels, icons, places in boxes and in the layout — leaves by the one
    owner (`without_the_drawings_of`) and is named in *warnings*, and the picture is drawn again by its
    type's own generator. A picture drawn by hand that still draws one of them is written by nobody: it is
    answered as an error, with what the reconcile said of it.
    """
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry  # noqa: PLC0415
    from src.infrastructure.app_bootstrap import process_runtime_catalogs  # noqa: PLC0415
    from src.infrastructure.artifact_index import shared_artifact_index  # noqa: PLC0415
    from src.infrastructure.verification.verifier_factory import build_artifact_verifier  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.diagram_reconcile import reconcile_diagrams  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.types import SyncDiagramToModelResult  # noqa: PLC0415

    index = shared_artifact_index([repo_root])
    index.refresh()
    heard: list[SyncDiagramToModelResult] = []
    reconcile_diagrams(
        repo_root=repo_root,
        verifier=build_artifact_verifier(ArtifactRegistry(index), catalogs=process_runtime_catalogs()),
        clear_repo_caches=lambda _changed: None, diagram_ids=[drec["id"]], dry_run=False, reconciled=set(),
        heard=heard,
    )
    (result,) = heard
    named = f"diagram '{drec['name']}'"
    warnings.extend(f"{named}: {warning}" for warning in result.warnings)
    return [f"{named}: {message}" for message in result.error_messages]


def _stage_deletions(preflight: dict, repo_root: Path, rm: Callable[[Path], None]) -> None:
    """Stage removal of owned entity/connection files and de-duplicated foreign connection files."""
    for rec in preflight["owned"]["entities"]:
        rm(repo_root / rec["path"])
    for rec in preflight["owned"]["connections"]:
        p = repo_root / rec["path"]
        if p.exists():
            rm(p)
    done: set[str] = set()
    for rec in preflight["foreign"]["connections"]:
        pth = rec["path"]
        if pth in done:
            continue
        done.add(pth)
        p = repo_root / pth
        if p.exists():
            rm(p)


def _cascade_apply(repo_root: Path, project_slug: str, preflight: dict) -> dict:
    """Execute the cascade delete. Caller must ensure apply_blocked_by is empty."""
    backups: list[tuple[Path, bytes | None]] = []
    staged: list[str] = []
    warnings: list[str] = []

    def _git(args: list[str]) -> None:
        run_git(repo_root, args)

    def _rm(path: Path) -> None:
        backups.append((path, path.read_bytes() if path.exists() else None))
        rel = str(path.relative_to(repo_root))
        _git(["rm", "-f", rel])
        staged.append(rel)

    def _told(said: list[str]) -> list[str]:
        """What the cascade heard, as its answer tells it: this envelope is the answer of every surface, so
        a place inside the repository is named relative to it here."""
        return [diagnostic_text(one, (repo_root,)) for one in said]

    def _failure(errors: list[str]) -> dict:
        rollback_cascade(backups, repo_root)
        return {
            "project": project_slug, "dry_run": False, "applied": False,
            "errors": _told(errors), "warnings": _told(warnings),
        }

    try:
        _stage_deletions(preflight, repo_root, _rm)

        for drec in preflight["foreign"]["diagrams"]:
            diagram_path = repo_root / drec["path"]
            if not diagram_path.exists():
                continue
            backups.append((diagram_path, diagram_path.read_bytes()))
            if refused := _reconcile_foreign_diagram(repo_root, drec, warnings):
                return _failure(refused)
            rel = str(diagram_path.relative_to(repo_root))
            _git(["add", rel])
            staged.append(rel)

        remove_from_groups_yaml(repo_root, project_slug)
        arch_groups = repo_root / ".arch-repo" / "groups.yaml"
        if arch_groups.exists():
            _git(["add", str(arch_groups.relative_to(repo_root))])
            staged.append(str(arch_groups.relative_to(repo_root)))

        errors = collect_verification_errors(repo_root)
        if errors:
            return _failure(errors)

    except Exception as exc:  # noqa: BLE001
        return _failure([str(exc)])

    return {
        "project": project_slug, "dry_run": False, "applied": True,
        "staged_paths": staged, "warnings": _told(warnings),
        "owned_deleted": len(preflight["owned"]["entities"]) + len(preflight["owned"]["connections"]),
        "foreign_connections_deleted": len(preflight["foreign"]["connections"]),
        "diagrams_updated": len(preflight["foreign"]["diagrams"]),
    }


# ---------------------------------------------------------------------------
# Entry point
# ---------------------------------------------------------------------------


def cascade_delete_model_project(
    repo_root: Path, project_slug: str, confirm: str, dry_run: bool,
) -> dict:
    """Entry point: preflight (dry_run=True) or apply (dry_run=False)."""
    if confirm != project_slug:
        raise ValueError(
            f"Model-project delete requires confirm={project_slug!r} (typed slug). Got {confirm!r}."
        )
    preflight = _cascade_preflight(repo_root, project_slug)
    if dry_run:
        return preflight
    if preflight["apply_blocked_by"]:
        return {
            **preflight, "dry_run": False, "applied": False,
            "errors": [
                f"Apply blocked: {len(preflight['apply_blocked_by'])} document(s) have links to "
                "entities in this project. Resolve them first."
            ],
        }
    return _cascade_apply(repo_root, project_slug, preflight)
