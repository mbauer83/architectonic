"""Format 15: an ArchiMate diagram stating a ruled grouping states both box switches `own` — detect, apply, scope,
idempotence, that nothing else in the file moves, and that the picture drawn from the upgraded file is the one
the ruled grouping drew before the switches existed.
"""

from __future__ import annotations

import re
from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.steps.archimate_box_switches import ArchimateBoxSwitchesStep
from src.domain.diagrams.layout.box_aliases import BoxKind, box_kind
from src.domain.diagrams.rendering_options import stated_options
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.rendering.diagram_builder import generate_puml_body
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)
from tests.support.archimate_scenes import DIAGRAM_TYPE, SCENES
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_REL = "diagram-catalog/diagrams/ARC@1.abc.a1.puml"
_DIAGRAM = """\
---
artifact-id: ARC@1.abc.a1
artifact-type: diagram
name: A1
diagram-type: archimate-layered
authored-groupings:
- id: g-app001
  label: Systems We Run
  rule:
    domain: application
extra-unknown-field: keep-me
---
@startuml a1
' rule: a comment in the body is not frontmatter
@enduml
"""
_STATING_ONE = _DIAGRAM.replace(
    "diagram-type: archimate-layered\n",
    "diagram-type: archimate-layered\nrendering-options:\n  direction: left_to_right\n  type_boxes: automatic\n",
)
_LISTED_ONLY = _DIAGRAM.replace("  rule:\n    domain: application\n", "  entity-ids: [APP@1.a.b]\n")
_NOT_ARCHIMATE = _DIAGRAM.replace("diagram-type: archimate-layered", "diagram-type: c4-component")


def _setup(tmp_path: Path, content: str = _DIAGRAM) -> Path:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    return path


def _applied(tmp_path: Path, content: str) -> str:
    path = _setup(tmp_path, content)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = ArchimateBoxSwitchesStep()
    step.apply(view, writer, step.detect(view))
    return path.read_text(encoding="utf-8")


def _frontmatter(text: str) -> dict:
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    return parse_yaml(reading.text)


def test_an_archimate_diagram_stating_a_ruled_grouping_is_found(tmp_path: Path) -> None:
    _setup(tmp_path)

    (finding,) = ArchimateBoxSwitchesStep().detect(FilesystemRepoUpgradeView(tmp_path))

    assert finding.auto_migratable and finding.location == _REL
    assert "layer_boxes: own" in finding.rewrite_summary and "type_boxes: own" in finding.rewrite_summary


def test_a_diagram_with_listed_groupings_only_or_of_another_type_is_left_alone(tmp_path: Path) -> None:
    for content in (_LISTED_ONLY, _NOT_ARCHIMATE):
        _setup(tmp_path, content)
        assert ArchimateBoxSwitchesStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_applying_states_both_switches_and_no_other_byte(tmp_path: Path) -> None:
    rewritten = _applied(tmp_path, _DIAGRAM)

    assert rewritten == _DIAGRAM.replace(
        "diagram-type: archimate-layered\n",
        "diagram-type: archimate-layered\nrendering-options:\n  layer_boxes: own\n  type_boxes: own\n",
    )


def test_a_value_the_diagram_states_is_kept_and_the_other_options_too(tmp_path: Path) -> None:
    fm = _frontmatter(_applied(tmp_path, _STATING_ONE))

    assert stated_options(fm) == {"direction": "left_to_right", "type_boxes": "automatic", "layer_boxes": "own"}
    assert fm["extra-unknown-field"] == "keep-me"


def _computed(body: str) -> list[str]:
    return [a for a in re.findall(r" as (\w+) \{", body) if box_kind(a, element_aliases=()) in (BoxKind.DOMAIN,
                                                                                                BoxKind.TYPE)]


def test_the_upgraded_diagram_draws_no_box_its_grouping_did_not(tmp_path: Path) -> None:
    """The pair: what the step writes, the renderer reads back as the boxes the ruled grouping implied — none
    computed. Without the step the same groupings get computed boxes round what they do not hold."""
    fm = _frontmatter(_applied(tmp_path, _DIAGRAM))
    scene = SCENES[0]

    def body(options: dict[str, str]) -> str:
        return generate_puml_body(
            scene.name, list(scene.entities), list(scene.connections), diagram_type=DIAGRAM_TYPE,
            authored_groupings=fm["authored-groupings"], rendering_options=options,
        )

    assert _computed(body(stated_options(fm))) == []
    assert _computed(body({})) != [], "the scene would compute boxes: the case above proves something"


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    _setup(tmp_path)
    registry = StepRegistry()
    registry.register(ArchimateBoxSwitchesStep())
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    first = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")
    second = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")

    assert first.applied_steps_after == ("d21-archimate-box-switches",)
    assert second.results == ()


def test_step_conformance_harness(tmp_path: Path) -> None:
    _setup(tmp_path)

    assert_step_preserves_unknown_content(
        ArchimateBoxSwitchesStep(),
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        location=_REL,
        unknown_marker="extra-unknown-field: keep-me",
    )
