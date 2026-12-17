"""No move names a file outside its mover's space, and every link to what moved still follows it. [4.6, I-20]

Moving a document or a diagram to another collection rewrites every link to it, in every file that cites it —
maintenance, which a file the mover cannot read needs as much as any. The move then answered `Updated document
link in <file>` for each of them, and a file's name is its artifact's id, slug included: a writer of one space
was told which documents of another cite their work.

Here Wanda, who writes the space `front` (the collections `open` and `annex`), moves a document and a diagram
of hers from `open` to `annex`, over REST and over MCP. A document in the other space cites each, and so does a
document of hers. The hidden document's link follows the move; no answer says its file name, its slug or its
id; the document she reads is still named.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from src.infrastructure.mcp import mcp_artifact_server
from tests.support.drawn_for_a_space import Served, served_writer_of_front
from tests.support.scoped_corpus import OPEN_A, OPEN_B, OPEN_DOC, OPEN_VIEW
from tests.support.search_visibility_fixtures import document_md, write_file

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open", "annex"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}
_HIDDEN_CITATION = "STD@1000000231.ShutCite.widget-secret-citation"
_OPEN_CITATION = "STD@1000000232.OpenCite.widget-citation"
_WRITE = mcp_artifact_server.mcp_write
#: The corpus files its documents as standards; a move asks the type where its collections are.
_STANDARD = (
    '{"abbreviation": "STD", "name": "Standard", "subdirectory": "standard", "frontmatter_schema": '
    '{"type": "object", "required": ["title", "status"], '
    '"properties": {"title": {"type": "string"}, "status": {"type": "string"}}}}'
)

#: what moves → (its file, relative to the repository, before and after the move).
_MOVED = {
    "document": (f"docs/standard/open/{OPEN_DOC}.md", f"docs/standard/annex/{OPEN_DOC}.md"),
    "diagram": (f"diagram-catalog/diagrams/open/{OPEN_VIEW}.puml", f"diagram-catalog/diagrams/annex/{OPEN_VIEW}.puml"),
}


def _citing(artifact_id: str, title: str, cited: str) -> str:
    return document_md(artifact_id, title) + f"\nSee [the cited work](../../../{cited}).\n"


def _served(tmp_path: Path, moved: str) -> Served:
    served = served_writer_of_front(tmp_path, _SPACES)
    cited = _MOVED[moved][0]
    write_file(served.root / ".arch-repo" / "documents" / "standard.json", _STANDARD)
    write_file(served.root / "docs" / "standard" / "closed" / f"{_HIDDEN_CITATION}.md",
               _citing(_HIDDEN_CITATION, "Widget Secret Citation", cited))
    write_file(served.root / "docs" / "standard" / "open" / f"{_OPEN_CITATION}.md",
               _citing(_OPEN_CITATION, "Widget Citation", cited))
    served.serve()
    return served


def _rest_document(served: Served) -> str:
    answer = served.asked("patch", f"/api/documents/{OPEN_DOC}", {"group": "annex", "dry_run": False})
    assert answer.status_code == 200, answer.text[:600]
    return answer.text


def _rest_diagram(served: Served) -> str:
    answer = served.asked("put", f"/api/diagrams/{OPEN_VIEW}", {
        "diagram_type": "c4-container", "name": "Widget view", "entity_ids": [OPEN_A, OPEN_B], "connection_ids": [],
        "group": "annex", "dry_run": False,
    })
    assert answer.status_code == 200, answer.text[:600]
    return answer.text


def _tool_document(served: Served) -> str:
    return served.called(_WRITE, "artifact_edit_document", {"artifact_id": OPEN_DOC, "group": "annex",
                                                             "dry_run": False})


def _tool_diagram(served: Served) -> str:
    return served.called(_WRITE, "artifact_edit_diagram", {"artifact_id": OPEN_VIEW, "group": "annex",
                                                            "dry_run": False})


#: case → (what moves, how it is moved).
_MOVES: dict[str, tuple[str, Callable[[Served], str]]] = {
    "REST document": ("document", _rest_document),
    "REST diagram": ("diagram", _rest_diagram),
    "MCP document": ("document", _tool_document),
    "MCP diagram": ("diagram", _tool_diagram),
}


@pytest.mark.parametrize("case", sorted(_MOVES))
@pytest.mark.verifies("REQ@1796315253.GvnkDiA")
def test_a_move_heals_every_link_and_names_only_what_its_mover_reads(tmp_path: Path, case: str) -> None:
    moved, move = _MOVES[case]
    served = _served(tmp_path, moved)
    after = _MOVED[moved][1]

    answer = move(served)

    assert (served.root / after).is_file(), answer[:600]
    hidden = (served.root / "docs" / "standard" / "closed" / f"{_HIDDEN_CITATION}.md").read_text(encoding="utf-8")
    file_name = Path(after).name
    assert f"annex/{file_name})" in hidden and f"open/{file_name})" not in hidden, "the hidden link follows the move"
    assert [said for said in (_HIDDEN_CITATION, "ShutCite", "widget-secret-citation", "Widget Secret") if said in answer
            ] == [], answer[:800]
    assert f"Updated document link in {_OPEN_CITATION}.md" in answer, answer[:800]
