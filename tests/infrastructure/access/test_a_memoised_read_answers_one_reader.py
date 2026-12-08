"""A memoised MCP read is the answer for the reader it was computed for, and for no other.

The memo stands in for a conditional GET on a transport that has none, and REST's tag already covers
who asked (`_entity_tag` takes the caller's mask version). The memo keyed an answer on the tool and its
arguments alone, so a reader kept from every requirement, asking what a reader of them had just asked,
was served the requirement out of the memo.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from src.infrastructure.mcp.mcp_artifact_server import mcp_read
from tests.support.scoped_corpus import OPEN_A
from tests.support.tool_calls import called_as
from tests.support.withheld_requirements import RestrictedReader, corpus, restricted_reader, serve

#: Reads requirements; kept from nothing this file asks about.
READS_REQUIREMENTS = """
forbid(principal, action == Action::"read", resource)
when { resource is Collection && resource.kind == ArtifactKind::"candidate-architecture" };
"""
Readers = tuple[RestrictedReader, RestrictedReader]


@pytest.fixture(scope="module")
def readers(tmp_path_factory: pytest.TempPathFactory) -> Readers:
    path = tmp_path_factory.mktemp("memo-per-reader")
    root = corpus(path)
    for name in ("sees", "kept"):
        (path / name).mkdir()
    return (
        restricted_reader(path / "sees", root, policies=READS_REQUIREMENTS),
        restricted_reader(path / "kept", root),
    )


def _call(reader: RestrictedReader, tool: str, arguments: dict[str, Any]) -> str:
    serve(reader.root)
    return called_as(reader.accounts, reader.wendy, mcp_read, tool, arguments, reader.root)


#: Each read, and what only an answer naming the requirement says — the refusal of a read repeats the id
#: it was asked for, so that read is held to the requirement's own prose.
@pytest.mark.parametrize(("tool", "arguments", "withheld"), [
    ("artifact_query_read_artifact", {"artifact_id": OPEN_A, "detail": "full"}, "About the Widget Alpha"),
    ("artifact_query_search_artifacts", {"query": "Widget Alpha"}, OPEN_A),
])
def test_a_reader_kept_from_an_artifact_is_not_served_anothers_memo(
    readers: Readers, tool: str, arguments: dict[str, Any], withheld: str,
) -> None:
    sees, kept = readers
    assert withheld in _call(sees, tool, arguments), "the control: a reader of requirements is answered"

    answer = _call(kept, tool, arguments)

    assert withheld not in answer, json.loads(answer) if answer.startswith("{") else answer
