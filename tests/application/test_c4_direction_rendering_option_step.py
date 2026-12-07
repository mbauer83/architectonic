"""Format 11: a C4 diagram's `diagram-entities._direction` becomes its `direction` rendering option — detect,
apply, scope, idempotence, that nothing but the key's own line moves, and that the picture drawn from the
upgraded file reads the way the old key said.
"""

from __future__ import annotations

from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.steps.c4_direction_rendering_option import C4DirectionRenderingOptionStep
from src.domain.diagrams.rendering_options import resolved_options, stated_options
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.diagram_type_registry import get_diagram_type
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_REL = "diagram-catalog/diagrams/CC@1.abc.c1.puml"
_DIAGRAM = """\
---
artifact-id: CC@1.abc.c1
artifact-type: diagram
name: C1
diagram-type: c4-component
diagram-format-version: 2
diagram-entities:
  _direction: top_to_bottom
  person:
  - id: p1
    name: Someone
connections: []
extra-unknown-field: keep-me
---
@startuml c1
' _direction: a comment in the body is not frontmatter
@enduml
"""
_ONLY_THE_DIRECTION = _DIAGRAM.replace("  person:\n  - id: p1\n    name: Someone\n", "")
_THE_DEFAULT = _DIAGRAM.replace("_direction: top_to_bottom", "_direction: left_to_right")
_FLOW_STYLE = _DIAGRAM.replace(
    "diagram-entities:\n  _direction: top_to_bottom\n  person:\n  - id: p1\n    name: Someone\n",
    "diagram-entities: {_direction: top_to_bottom, person: [{id: p1, name: Someone}]}\n",
)
_NOT_C4 = _DIAGRAM.replace("diagram-type: c4-component", "diagram-type: activity")


def _setup(tmp_path: Path, content: str = _DIAGRAM) -> Path:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    return path


def _applied(tmp_path: Path, content: str) -> str:
    path = _setup(tmp_path, content)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = C4DirectionRenderingOptionStep()
    step.apply(view, writer, step.detect(view))
    return path.read_text(encoding="utf-8")


def _frontmatter(text: str) -> dict:
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    return parse_yaml(reading.text)


def test_a_c4_diagram_stating_its_direction_among_its_entities_is_found(tmp_path: Path) -> None:
    _setup(tmp_path)

    (finding,) = C4DirectionRenderingOptionStep().detect(FilesystemRepoUpgradeView(tmp_path))

    assert finding.auto_migratable and finding.location == _REL
    assert "rendering-options.direction" in finding.rewrite_summary


def test_a_key_of_that_name_on_another_type_is_left_alone(tmp_path: Path) -> None:
    _setup(tmp_path, _NOT_C4)

    assert C4DirectionRenderingOptionStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_applying_moves_the_value_and_no_other_byte(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _DIAGRAM)

    assert rewritten == _DIAGRAM.replace("  _direction: top_to_bottom\n", "").replace(
        "diagram-type: c4-component\n", "diagram-type: c4-component\nrendering-options:\n  direction: top_to_bottom\n",
    )


def test_the_default_is_dropped_rather_than_stored(tmp_path: Path) -> None:
    fm = _frontmatter(_applied(tmp_path, _THE_DEFAULT))

    assert "rendering-options" not in fm and "_direction" not in fm["diagram-entities"]


def test_entities_left_with_nothing_stay_a_mapping(tmp_path: Path) -> None:
    fm = _frontmatter(_applied(tmp_path, _ONLY_THE_DIRECTION))

    assert fm["diagram-entities"] == {} and fm["rendering-options"] == {"direction": "top_to_bottom"}


def test_a_block_the_line_cannot_be_cut_from_is_written_again_alone(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _FLOW_STYLE)

    fm = _frontmatter(rewritten)
    assert fm["diagram-entities"] == {"person": [{"id": "p1", "name": "Someone"}]}
    assert fm["rendering-options"] == {"direction": "top_to_bottom"}
    assert fm["extra-unknown-field"] == "keep-me"


def test_the_upgraded_diagram_is_drawn_the_way_the_old_key_said(tmp_path: Path) -> None:
    """The pair: what the step writes, the renderer reads back as the direction the old key stated."""
    fm = _frontmatter(_applied(tmp_path, _DIAGRAM))
    module = get_diagram_type("c4-component")

    body = module.renderer.render_body(
        "C1", [], [], "c4-component", tmp_path, diagram_entities={"container": [{"id": "core", "name": "Core"}]},
        rendering_options=resolved_options(module.rendering_options, stated_options(fm)),
    )

    assert "top to bottom direction" in body and "left to right direction" not in body


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    _setup(tmp_path)
    registry = StepRegistry()
    registry.register(C4DirectionRenderingOptionStep())
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    first = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")
    second = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")

    assert first.applied_steps_after == ("d18-c4-direction-rendering-option",)
    assert second.results == ()


def test_step_conformance_harness(tmp_path: Path) -> None:
    _setup(tmp_path)

    assert_step_preserves_unknown_content(
        C4DirectionRenderingOptionStep(),
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        location=_REL,
        unknown_marker="extra-unknown-field: keep-me",
    )
