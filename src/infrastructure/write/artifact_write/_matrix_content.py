"""Matrix-diagram table content: entity/diagram id inference and auto-linking.

Split out of ``matrix.py`` so both ``create_matrix`` and metadata-only matrix
edits can share the same table-content composition without duplicating it.
"""

import os
import re
from collections.abc import Callable
from pathlib import Path

import yaml

from src.application.verification.artifact_verifier import ArtifactRegistry
from src.config.repo_paths import DIAGRAM_CATALOG, DIAGRAMS
from src.domain.markdown_table import tables_in, text_lines
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.write.artifact_write.staged_workspace import live_root_for, overlay_paths

_ENTITY_ID_PATTERN = re.compile(r"\b([A-Z]{2,6}@\d+\.[A-Za-z0-9_-]+\.[A-Za-z0-9_-]+(?:\.[A-Za-z0-9_-]+)*)\b")


def _infer_entity_ids_from_matrix(markdown: str) -> list[str]:
    found = sorted(set(_ENTITY_ID_PATTERN.findall(markdown)))
    return found


def _read_frontmatter(path: Path) -> dict[str, object]:
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        return parse_frontmatter(content)
    except yaml.YAMLError:
        return {}


def _display_name_from_entity_file(path: Path, artifact_id: str) -> str:
    fm = _read_frontmatter(path)
    name = str(fm.get("name", "")).strip()
    if not name:
        return artifact_id
    return name


def _rewriting_unlinked_rows(matrix_markdown: str, rewrite: Callable[[str], str]) -> str:
    """The body with `rewrite` applied to each table row that carries no link yet.

    Which lines are rows is the table reading's answer, so a delimiter row, prose that merely opens
    with a pipe, and a table shown inside a code fence are all left as they are.
    """
    lines = text_lines(matrix_markdown)
    rows = {at for table in tables_in(matrix_markdown) for at in table.cell_lines}
    return "\n".join(
        rewrite(line) if at in rows and "](" not in line else line for at, line in enumerate(lines)
    )


def _linkify_matrix_ids(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    matrix_markdown: str,
    candidate_entity_ids: list[str],
    home: Path | None = None,
) -> tuple[str, int]:
    """Replace plain entity IDs with markdown links relative to `home`, the directory the matrix is written in.

    `home` defaults to the ungrouped diagrams directory, where a new matrix is written.
    """

    base = home or repo_root / DIAGRAM_CATALOG / DIAGRAMS
    id_to_relpath: dict[str, str] = {}
    id_to_link_text: dict[str, str] = {}

    for entity_id in candidate_entity_ids:
        p = registry.find_file_by_id(entity_id)
        if p is None:
            continue
        rel = os.path.relpath(str(p), start=str(base)).replace("\\", "/")
        id_to_relpath[entity_id] = rel
        id_to_link_text[entity_id] = _display_name_from_entity_file(p, entity_id)

    if not id_to_relpath:
        return matrix_markdown, 0

    replaced = 0

    def repl(match: re.Match[str]) -> str:
        nonlocal replaced
        artifact_id = match.group(1)
        target = id_to_relpath.get(artifact_id)
        if target is None:
            return artifact_id
        link_text = id_to_link_text.get(artifact_id, artifact_id)
        replaced += 1
        return f"[{link_text}]({target})"

    return _rewriting_unlinked_rows(matrix_markdown, lambda line: _ENTITY_ID_PATTERN.sub(repl, line)), replaced


def _listed(directory: Path, pattern: str) -> list[Path]:
    """The files of `directory` itself matching `pattern`, as the repository would list them."""
    return [path for path in overlay_paths(directory, (pattern,)) if path.parent == directory]


def _build_diagram_id_to_relpath(*, diagrams_dir: Path, registry: ArtifactRegistry) -> dict[str, str]:
    diagram_map: dict[str, str] = {}
    _ = registry

    if diagrams_dir.exists() or live_root_for(diagrams_dir) is not None:
        for p in _listed(diagrams_dir, "*.puml"):
            if p.name.startswith("_"):
                continue
            diagram_map.setdefault(p.stem, p.name)
        for p in _listed(diagrams_dir, "*.md"):
            if p.name.startswith("_"):
                continue
            fm = _read_frontmatter(p)
            artifact_id = str(fm.get("artifact-id", "")).strip()
            if artifact_id:
                diagram_map.setdefault(artifact_id, p.name)
            diagram_map.setdefault(p.stem, p.name)

    return diagram_map


def _linkify_known_tokens_in_matrix_rows(
    *,
    matrix_markdown: str,
    diagram_id_to_relpath: dict[str, str],
) -> tuple[str, int]:
    """Link known diagram artifact IDs inside plain table rows."""

    if not diagram_id_to_relpath:
        return matrix_markdown, 0

    replaced = 0

    def replace_token_links(line: str, mapping: dict[str, str]) -> str:
        nonlocal replaced
        out = line
        for token in sorted(mapping.keys(), key=len, reverse=True):
            pattern = re.compile(rf"\b{re.escape(token)}\b")

            def _repl(m: re.Match[str], token_value: str = token) -> str:
                nonlocal replaced
                replaced += 1
                return f"[{token_value}]({mapping[token_value]})"

            out = pattern.sub(_repl, out)
        return out

    linked = _rewriting_unlinked_rows(matrix_markdown, lambda line: replace_token_links(line, diagram_id_to_relpath))
    return linked, replaced


def compose_matrix_body(
    *,
    repo_root: Path,
    registry: ArtifactRegistry,
    matrix_markdown: str,
    home: Path,
    infer_entity_ids: bool = True,
    auto_link_entity_ids: bool = True,
) -> str:
    """Auto-link bare entity/diagram ids inside matrix table rows into markdown links.

    Every link is relative to `home`, the directory the matrix file lives in: a matrix kept in a
    diagram-collection group sits one level below the diagrams directory, so a link computed from the
    diagrams directory would point one level short.

    Idempotent: already-linked rows (containing ``](``) are left untouched, so
    calling this again on a previously-composed body is a no-op.
    """
    inferred_entities: list[str] = []
    if infer_entity_ids:
        inferred_entities = _infer_entity_ids_from_matrix(matrix_markdown)

    body_markdown = matrix_markdown
    if auto_link_entity_ids:
        ids_for_links = inferred_entities if inferred_entities else _infer_entity_ids_from_matrix(matrix_markdown)
        body_markdown, _ = _linkify_matrix_ids(
            repo_root=repo_root, registry=registry,
            matrix_markdown=matrix_markdown, candidate_entity_ids=ids_for_links, home=home,
        )

        diagrams_dir = repo_root / DIAGRAM_CATALOG / DIAGRAMS
        diagram_links = {
            token: os.path.relpath(str(diagrams_dir / name), start=str(home)).replace("\\", "/")
            for token, name in _build_diagram_id_to_relpath(diagrams_dir=diagrams_dir, registry=registry).items()
        }
        body_markdown, _ = _linkify_known_tokens_in_matrix_rows(
            matrix_markdown=body_markdown, diagram_id_to_relpath=diagram_links,
        )

    return body_markdown
