"""The nested `binding:` shorthand is described in the form the write reads.

`artifact_create_diagram` offered it as "single-target shorthand: entity_id, connection_id, or
diagram_local", which a caller reads as `binding: {entity_id: …}`. The write reads
`binding: {target: {entity_id: …}}` (`BINDING_SHORTHAND_SCHEMA`), and turned the first form away with
"'target' must be a dict, got NoneType" — true, and no help to someone who had followed the description.

The pair is held here: the form the description states is the form the write accepts, and the refusal
of the other form states it too.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.modeling.binding_normalize import normalize_bindings
from src.domain.diagrams.bindings import BINDING_SHORTHAND_FORM
from src.infrastructure.mcp import mcp_artifact_server as mcp


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


@pytest.fixture()
def authority(repo: Path) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name="Credential Authority", dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _sequence_with(repo: Path, binding: dict[str, object]) -> dict[str, object]:
    return mcp.artifact_create_diagram(
        diagram_type="sequence", name="Decide a Request",
        diagram_entities={"lifeline": [
            {"id": "client", "label": "Client", "participant_type": "actor"},
            {"id": "credauth", "label": "Credential Authority", "participant_type": "control",
             "binding": binding},
        ]},
        dry_run=False, repo_root=str(repo),
    )


def test_the_form_the_description_states_is_the_form_that_is_read(authority: str) -> None:
    assert "binding: {target: {entity_id: '<id>'}}" in BINDING_SHORTHAND_FORM

    bindings = normalize_bindings(
        {"lifeline": [{"id": "credauth", "label": "Authority", "binding": {"target": {"entity_id": authority}}}]},
        None,
    )

    assert [(b.subject.id, b.correspondence_kind, b.target.entity_id) for b in bindings] == [
        ("credauth", "represents", authority)
    ]


def test_the_form_without_a_target_is_refused_with_the_form_that_is_read(repo: Path, authority: str) -> None:
    with pytest.raises(ValueError) as refusal:
        _sequence_with(repo, {"entity_id": authority})

    assert "'credauth'" in str(refusal.value)
    assert BINDING_SHORTHAND_FORM in str(refusal.value)


def test_the_tool_describes_the_shorthand_in_that_form() -> None:
    from src.infrastructure.mcp.mcp_artifact_server import mcp_write  # noqa: PLC0415

    tools = {tool.name: tool for tool in mcp_write._tool_manager.list_tools()}  # type: ignore[attr-defined]
    description = tools["artifact_create_diagram"].description

    assert BINDING_SHORTHAND_FORM in description
    assert "single-target shorthand: entity_id" not in description
