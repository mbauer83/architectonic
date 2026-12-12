"""A host's assignment of an artifact is drawn by nesting the artifact inside the host.

ArchiMate permits nesting to show assignment, and deployment is drawn that way: the image inside the container that
runs it. The ontology names the pairs (`nested_relationships`) and `ConnectionTypeInfo.drawn_nested` answers for
every renderer. Assignment elsewhere keeps its arrow, and composition still nests.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.infrastructure.rendering.diagram_builder import generate_puml_body
from tests.support.archimate_scenes import connection, entity

_NODE = entity("host", "technology-node", "Host")
_DEVICE = entity("box", "device", "Box")
_IMAGE = entity("image", "artifact", "Image")
_COMPONENT = entity("app", "application-component", "App")
_FUNCTION = entity("job", "function", "Job")


def _body(tmp_path: Path, entities, connections, diagram_type: str = "archimate-technology") -> str:  # noqa: ANN001
    return generate_puml_body("Deployment", entities, connections, diagram_type=diagram_type, repo_root=tmp_path)


def _alias(record) -> str:  # noqa: ANN001
    return record.display_alias


@pytest.mark.parametrize("host", [_NODE, _DEVICE], ids=["technology-node", "device"])
def test_the_artifact_is_drawn_inside_its_host_and_no_arrow_joins_them(tmp_path: Path, host) -> None:  # noqa: ANN001
    body = _body(tmp_path, [host, _IMAGE], [connection(host, "assignment", _IMAGE)])

    opened = body.index(f" as {_alias(host)} {{")
    closed = body.index("\n}", opened)
    assert f" as {_alias(_IMAGE)}" in body[opened:closed], body
    drawn = body.split("@startuml")[-1]
    assert f"{_alias(host)} -" not in drawn and f"({_alias(host)}, {_alias(_IMAGE)}" not in drawn, drawn


def test_an_assignment_between_other_types_keeps_its_arrow(tmp_path: Path) -> None:
    body = _body(tmp_path, [_COMPONENT, _FUNCTION], [connection(_COMPONENT, "assignment", _FUNCTION)],
                 diagram_type="archimate-application")

    drawn = body.split("@startuml")[-1]
    assert f" as {_alias(_COMPONENT)} {{" not in drawn, drawn
    assert _alias(_COMPONENT) in drawn.split(f" as {_alias(_FUNCTION)}")[-1], drawn
