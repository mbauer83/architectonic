"""A repository in two groups, for tests of what a reader with a restricted scope is shown.

`open` and `closed` each hold entities, a relation inside the group, a document and a diagram; one
relation and one diagram reach from `open` into `closed`. Everything matches the query `widget`.
"""

from __future__ import annotations

from pathlib import Path

from src.domain.artifact_id import connection_id, stable_conn_id
from tests.support.search_visibility_fixtures import document_md, entity_md, write_file

OPEN_A = "REQ@1000000201.OpenA.widget-alpha"
OPEN_B = "REQ@1000000202.OpenB.widget-beta"
SHUT_A = "REQ@1000000203.ShutA.widget-gamma"
SHUT_B = "REQ@1000000204.ShutB.widget-delta"
INSIDE = stable_conn_id(connection_id(OPEN_A, OPEN_B, "archimate-association"))
CROSSING = stable_conn_id(connection_id(OPEN_B, SHUT_A, "archimate-association"))
SHUT_INSIDE = stable_conn_id(connection_id(SHUT_A, SHUT_B, "archimate-association"))
OPEN_DOC = "STD@1000000205.OpenDoc.widget-standard"
SHUT_DOC = "STD@1000000206.ShutDoc.widget-secret-standard"
OPEN_VIEW = "DIA@1000000207.OpenView.widget-view"
CROSSING_VIEW = "DIA@1000000208.CrossView.widget-crossing-view"
SHUT_VIEW = "DIA@1000000209.ShutView.widget-closed-view"
CLOSED = {SHUT_A, SHUT_B, CROSSING, SHUT_INSIDE, SHUT_DOC, CROSSING_VIEW, SHUT_VIEW}


def entity_in(root: Path, group: str, artifact_id: str, name: str, *, to: tuple[str, ...] = ()) -> None:
    folder = root / "projects" / group / "model" / "motivation" / "requirement"
    write_file(folder / f"{artifact_id}.md", entity_md(artifact_id, "requirement", name, body=f"About the {name}."))
    if to:
        write_file(
            folder / f"{artifact_id}.outgoing.md",
            f"---\nsource-entity: {artifact_id}\nversion: 0.1.0\nstatus: draft\n---\n\n<!-- §connections -->\n\n"
            + "".join(f"### archimate-association → {target}\n\n" for target in to),
        )


def diagram_in(root: Path, group: str, artifact_id: str, entities: list[str], connections: list[str]) -> None:
    write_file(
        root / "diagram-catalog" / "diagrams" / group / f"{artifact_id}.puml",
        f"---\nartifact-id: {artifact_id}\nartifact-type: diagram\ndiagram-type: c4-container\n"
        f"name: Widget view {artifact_id[4:14]}\nversion: 0.1.0\nstatus: draft\nlast-updated: '2026-01-01'\n"
        "entity-ids-used:\n" + "".join(f"  - {one}\n" for one in entities)
        + "connection-ids-used:\n" + "".join(f"  - {one}\n" for one in connections)
        + "---\n@startuml\n@enduml\n",
    )


def two_group_repository(tmp_path: Path, engagement: str = "ENG-SCOPE") -> Path:
    """An engagement repository with the groups `open` and `closed`, and content that crosses between them."""
    root = tmp_path / "engagements" / engagement / "architecture-repository"
    entity_in(root, "open", OPEN_A, "Widget Alpha", to=(OPEN_B,))
    entity_in(root, "open", OPEN_B, "Widget Beta", to=(SHUT_A,))
    entity_in(root, "closed", SHUT_A, "Widget Gamma", to=(SHUT_B,))
    entity_in(root, "closed", SHUT_B, "Widget Delta")
    write_file(root / "docs" / "standard" / "open" / f"{OPEN_DOC}.md", document_md(OPEN_DOC, "Widget Standard"))
    write_file(root / "docs" / "standard" / "closed" / f"{SHUT_DOC}.md", document_md(SHUT_DOC, "Widget Secret"))
    diagram_in(root, "open", OPEN_VIEW, [OPEN_A, OPEN_B], [INSIDE])
    diagram_in(root, "open", CROSSING_VIEW, [OPEN_B, SHUT_A], [])
    diagram_in(root, "closed", SHUT_VIEW, [SHUT_A, SHUT_B], [SHUT_INSIDE])
    return root


SHUT_PAD = "SCR@1000000210.ShutPad.widget-pad"


def with_what_no_space_holds(root: Path) -> Path:
    """Adds to the repository what is filed in no space and still speaks of the closed group: a scratchpad
    bound to one of its entities, a commit, and an uncommitted change to one of its files."""
    import subprocess  # noqa: PLC0415

    write_file(
        root / "scratchpads" / "uncategorized" / f"{SHUT_PAD}.scratchpad.yaml",
        f"artifact-id: {SHUT_PAD}\nartifact-type: scratchpad\nname: Thinking about Widget Gamma\n"
        "description: a pad\nversion: 0.1.0\nstatus: active\nmeta-ontology: archimate-4\nnotes:\n"
        "  - id: n1\n    title: A thought\n    destination: element\n    element-type: requirement\n"
        f"    model-ref:\n      artifact-id: {SHUT_A}\n      kind: bound\n",
    )
    for command in (
        ["init", "-q"], ["config", "user.email", "t@example.org"], ["config", "user.name", "T"], ["add", "-A"],
        ["commit", "-q", "-m", "Introduce Widget Gamma"],
    ):
        subprocess.run(["git", *command], cwd=root, check=True)
    changed = root / "projects" / "closed" / "model" / "motivation" / "requirement" / f"{SHUT_B}.md"
    changed.write_text(changed.read_text(encoding="utf-8") + "\nMore about it.\n", encoding="utf-8")
    return root
