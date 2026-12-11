"""A diagram is read over MCP with each of its parts stated once, and one part by name.

The full read of a diagram rendered from its own elements stated every one of them three times: in the
stored file's frontmatter, in the record parsed from it, and in a copy of `diagram-entities`. A sequence
of forty messages, an 11 KB file, answered 55 KB and was refused, so the element list an edit must
resend could not be read. Held here on a sequence and an activity diagram this test writes, as a client
is answered — through a session, where the response budget is applied:

* the full read is answered, with the body as `puml` and the record as `extra`, nothing twice;
* what it answers is what the file holds: the body, and every key of the record with its value;
* `section=` answers one part alone, on its own or with `detail`, and the parts together are the whole;
* a diagram too large to read whole is refused naming `section`, and every section of it is answered;
* a section the diagram does not have is refused naming the ones it has;
* a document's section is answered with its text without `detail='full'` being asked for.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.artifacts.parsing import parse_diagram_source
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from tests.support.mcp_client_session import answer_as_a_client, call_as_a_client

_STEPS = 40


@pytest.fixture()
def repo(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    enterprise = tmp_path / "enterprise" / "architecture-repository"
    for repository in (root, enterprise):
        for directory in ("model", "docs", "diagram-catalog/diagrams"):
            (repository / directory).mkdir(parents=True)
    monkeypatch.setenv("ARCH_MCP_MODEL_REPO_ROOT", str(root))
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    return root


def _component(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _sequence(repo: Path, steps: int = _STEPS) -> str:
    parts = [_component(repo, f"Part {number}") for number in range(4)]
    lifelines = [
        {"id": f"l{number}", "label": f"Lifeline {number}", "binding": {"target": {"entity_id": part}}}
        for number, part in enumerate(parts)
    ]
    messages = [
        {"id": f"m{number}", "label": f"message {number} asks the next part to do its step", "arrow": "sync"}
        for number in range(steps)
    ]
    connections = [
        {"id": f"{end}{number}", "conn_type": conn_type, "source": f"m{number}", "target": f"l{(number + shift) % 4}"}
        for number in range(steps)
        for end, conn_type, shift in (("f", "seq-from", 0), ("t", "seq-to", 1))
    ]
    made = mcp.artifact_create_diagram(
        diagram_type="sequence", name="A Long Exchange",
        diagram_entities={"lifeline": lifelines, "message": messages}, diagram_connections=connections,
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _activity(repo: Path) -> str:
    handler = _component(repo, "Handler")
    actions = [{"id": f"a{number}", "label": f"Step {number} of the long procedure"} for number in range(_STEPS)]
    connections = [
        *({"id": f"l{number}", "conn_type": "step-in-lane", "source": f"a{number}", "target": "ln1"}
          for number in range(_STEPS)),
        *({"id": f"f{number}", "conn_type": "step-flow", "source": f"a{number}", "target": f"a{number + 1}"}
          for number in range(_STEPS - 1)),
    ]
    made = mcp.artifact_create_diagram(
        diagram_type="activity", name="A Long Procedure",
        diagram_entities={
            "swimlane": [{"id": "ln1", "label": "Handler", "binding": {"target": {"entity_id": handler}}}],
            "action": actions,
        },
        diagram_connections=connections, dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


_WRITTEN = {"sequence": _sequence, "activity": _activity}


def _read(artifact_id: str, **arguments: object) -> dict[str, Any]:
    answer = answer_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id=artifact_id, **arguments)
    assert "error" not in answer, f"the read was refused: {str(answer)[:600]}"
    return dict(answer["result"])


def _stored(repo: Path, artifact_id: str) -> dict[str, Any]:
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{artifact_id}.puml"))
    return parse_diagram_source(path.read_text(encoding="utf-8"))


@pytest.mark.parametrize("kind", sorted(_WRITTEN))
def test_the_full_read_is_answered_and_states_each_part_once(repo: Path, kind: str) -> None:
    diagram = _WRITTEN[kind](repo)
    stored = _stored(repo, diagram)

    read = _read(diagram, detail="full")

    assert read["puml"] == stored["puml_body"]
    assert read["extra"]["diagram-entities"] == stored["frontmatter"]["diagram-entities"]
    assert read["extra"]["connections"] == stored["frontmatter"]["connections"]
    assert read["sections"] == ["puml", *read["extra"]]
    assert "puml_source" not in read and "diagram_entities" not in read, "no part is stated a second time"


@pytest.mark.parametrize("kind", sorted(_WRITTEN))
def test_the_sections_together_are_the_whole_read(repo: Path, kind: str) -> None:
    diagram = _WRITTEN[kind](repo)
    whole = _read(diagram, detail="full")

    by_section = {section: _read(diagram, section=section) for section in whole["sections"]}

    assert by_section["puml"]["puml"] == whole["puml"] and "extra" not in by_section["puml"]
    assert {
        section: read["extra"][section] for section, read in by_section.items() if section != "puml"
    } == whole["extra"]
    assert all(set(read.get("extra", {})) <= {section} for section, read in by_section.items())
    assert _read(diagram, section="bindings", detail="full") == by_section["bindings"]


def test_the_summary_names_the_sections_without_their_content(repo: Path) -> None:
    read = _read(_sequence(repo))

    assert "puml" in read["sections"] and "diagram-entities" in read["sections"]
    assert "puml" not in read and "extra" not in read


def test_a_section_the_diagram_does_not_have_is_refused_naming_the_ones_it_has(repo: Path) -> None:
    refused = call_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id=_sequence(repo), section="lanes")

    assert refused.is_error
    told = "".join(getattr(block, "text", "") for block in refused.content)
    assert "no section 'lanes'" in told and "diagram-entities" in told and "puml" in told


def test_a_diagram_too_large_to_read_whole_is_refused_naming_section_and_read_by_it(repo: Path) -> None:
    diagram = _sequence(repo, steps=2 * _STEPS)

    refused = answer_as_a_client(mcp_read, "artifact_query_read_artifact", artifact_id=diagram, detail="full")

    assert refused["error"]["code"] == "response_too_large"
    assert refused["error"]["details"]["narrow_by"] == ["detail", "section"]
    sections = _read(diagram)["sections"]
    messages = _read(diagram, section="diagram-entities")["extra"]["diagram-entities"]["message"]
    assert len(messages) == 2 * _STEPS
    assert all(_read(diagram, section=section) for section in sections), "every section is inside the budget"


def test_a_documents_section_is_answered_with_its_text_whatever_detail_says(repo: Path) -> None:
    schemata = repo / ".arch-repo" / "documents"
    schemata.mkdir(parents=True)
    (schemata / "adr.json").write_text(json.dumps({"abbreviation": "ADR", "sections": []}), encoding="utf-8")
    made = mcp.artifact_create_document(
        doc_type="adr", title="Keep The Queue", dry_run=False, repo_root=str(repo),
        body="## Context\n\n" + "Filler sentence about the surroundings. " * 20
        + "\n\n## Decision\n\nThe queue stays, and at most three workers read it.\n",
    )
    assert made["wrote"], made

    read = _read(str(made["artifact_id"]), section="Decision")

    assert read["content_text"] == "The queue stays, and at most three workers read it."
