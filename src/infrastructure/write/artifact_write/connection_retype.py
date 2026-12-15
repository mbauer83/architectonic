"""Retyping a stored relation: one connection of one type becomes the same connection of another.

The product has no retype for an author — a different relationship is removed and stated again — but an
upgrade has to make one where a released catalogue permitted a type the current one refuses (a technology
node's aggregation of an artifact, which ArchiMate states as assignment). Removing and adding would lose
what a diagram draws: a removal takes the relation out of every diagram, and adding it again puts it in
none, because a reconcile never adopts a relation it was not told to draw.

So the retype is one write over the parts that name the relation by its id, through the write path that
owns each part:

* the source's `.outgoing.md`: its section is re-composed with the new type, description, multiplicities,
  specializations and metadata carried as they were, and the file is verified as every edit's is;
* each diagram that records the relation: its `connection-ids-used` and the `edge-labels` keyed by it are
  respelled through the diagram edit, and the diagram is reconciled, so a body the product draws is drawn
  again for the new type. A body drawn by hand is kept as drawn, as a reconcile keeps it, and named in the
  answer: it may still draw the old type's arrow.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from src.application.verification.artifact_verifier import ArtifactRegistry, ArtifactVerifier
from src.domain.artifact_id import MalformedArtifactIdError, connection_id, parse_connection_id
from src.domain.repository.frontmatter import parse_frontmatter

from .connection import _resolve_outgoing_path
from .connection_edit import _rewritten_outgoing, _write_verify_clear
from .diagram_edit import edit_diagram
from .diagram_reconcile import reconcile_diagrams
from .enterprise_edit_arguments import EDGE_LABELS_UNSET
from .recorded_connection import is_the_connection, not_found


@dataclass(frozen=True)
class Retyped:
    """What a retype wrote: the relation's new id, the diagrams respelled, and those whose body the product
    does not draw (kept as drawn)."""

    relation: str
    diagrams: tuple[str, ...]
    drawn_by_hand: tuple[str, ...]


def retype_connection(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None],
    assert_write_root: Callable[[Path], None],
    source_entity: str,
    target_entity: str,
    from_type: str,
    to_type: str,
) -> Retyped:
    """Retype the stored relation `source_entity —from_type→ target_entity` to `to_type`; ValueError where
    it is not stored, or the retyped file does not verify (nothing is then written)."""
    assert_write_root(repo_root)
    old, new = connection_id(source_entity, target_entity, from_type), connection_id(
        source_entity, target_entity, to_type,
    )
    drawing = [diagram.artifact_id for diagram in registry.diagrams_referencing_artifact(old)]
    _retype_the_section(repo_root, registry, verifier, clear_repo_caches, source_entity, target_entity,
                        from_type, to_type, new)
    for diagram_id in drawing:
        _respell_the_diagram(
            repo_root, registry, verifier, clear_repo_caches, assert_write_root, diagram_id, old, new,
        )
    actions = reconcile_diagrams(
        repo_root=repo_root, verifier=verifier, clear_repo_caches=clear_repo_caches, diagram_ids=drawing,
        dry_run=False, reconciled=set(), assert_write_root=assert_write_root,
    ) if drawing else []
    kept = tuple(str(action["artifact_id"]) for action in actions if action.get("body_kept"))
    return Retyped(new, tuple(drawing), kept)


def _retype_the_section(
    repo_root: Path, registry: ArtifactRegistry, verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None], source_entity: str, target_entity: str, from_type: str,
    to_type: str, new: str,
) -> None:
    from .parse_existing import parse_outgoing_file  # noqa: PLC0415

    outgoing_path = _resolve_outgoing_path(registry, source_entity)
    parsed = parse_outgoing_file(outgoing_path)
    found = [conn for conn in parsed.connections if is_the_connection(conn, from_type, target_entity)]
    if not found:
        raise not_found(from_type, target_entity, outgoing_path)
    for conn in found:
        conn["connection_type"] = to_type
    content = _rewritten_outgoing(registry, source_entity, parsed, list(parsed.connections))
    written = _write_verify_clear(outgoing_path, content, verifier, new, clear_repo_caches, repo_root)
    if not written.wrote:
        raise ValueError(f"Retyping {new} was refused: " + written.refused_because([repo_root]))


def _respell_the_diagram(
    repo_root: Path, registry: ArtifactRegistry, verifier: ArtifactVerifier,
    clear_repo_caches: Callable[[Path], None], assert_write_root: Callable[[Path], None], diagram_id: str,
    old: str, new: str,
) -> None:
    path = registry.find_file_by_id(diagram_id)
    if path is None:
        return
    frontmatter = parse_frontmatter(path.read_text(encoding="utf-8"))
    stated = frontmatter.get("connection-ids-used")
    listed = [str(one) for one in stated] if isinstance(stated, list) else []
    labels = frontmatter.get("edge-labels")
    # The label moves: the old key is stated removed and the new one set, so neither is left to the rule that
    # takes the label of a relation no longer drawn away (`labels_whose_relation_left`).
    respelled_labels: dict[str, str | None] | None = {
        **{str(key): None for key in labels if _same(key, old)},
        **{new: str(label) for key, label in labels.items() if _same(key, old)},
    } if isinstance(labels, dict) and any(_same(key, old) for key in labels) else None
    written = edit_diagram(
        assert_write_root=assert_write_root, repo_root=repo_root, verifier=verifier,
        clear_repo_caches=clear_repo_caches, artifact_id=diagram_id,
        connection_ids_used=[new if _same(one, old) else one for one in listed],
        edge_labels=respelled_labels if respelled_labels is not None else EDGE_LABELS_UNSET,  # type: ignore[arg-type]
        dry_run=False,
    )
    if not written.wrote:
        raise ValueError(f"Respelling {new} in {diagram_id} was refused: " + written.refused_because([repo_root]))


def _same(written: object, relation: str) -> bool:
    try:
        return parse_connection_id(str(written)) == parse_connection_id(relation)
    except MalformedArtifactIdError:
        return False
