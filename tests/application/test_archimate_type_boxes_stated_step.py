"""Format 16: an ArchiMate diagram that states no type box switch states `type_boxes: automatic` — the three
statements a diagram can make (none, on, off), scope, idempotence, that nothing else in the file moves, and that
the picture drawn from the upgraded file is the one drawn before type boxes became the author's choice.
"""

from __future__ import annotations

import re
import warnings
from pathlib import Path

import pytest

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry, build_registry
from src.application.repository_upgrade.steps.archimate_type_boxes_stated import ArchimateTypeBoxesStatedStep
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
_STATING_NONE = """\
---
artifact-id: ARC@1.abc.a1
artifact-type: diagram
name: A1
diagram-type: archimate-layered
extra-unknown-field: keep-me
---
@startuml a1
@enduml
"""
_STATING_ON = _STATING_NONE.replace(
    "diagram-type: archimate-layered\n",
    "diagram-type: archimate-layered\nrendering-options:\n  direction: left_to_right\n  type_boxes: automatic\n",
)
_STATING_OFF = _STATING_ON.replace("type_boxes: automatic", "type_boxes: own")
_STATING_ANOTHER = _STATING_ON.replace("  type_boxes: automatic\n", "")
_RULED = _STATING_NONE.replace(
    "extra-unknown-field", "authored-groupings:\n- id: g-app001\n  label: Systems\n  rule:\n    domain: application\n"
    "extra-unknown-field",
)
_NOT_ARCHIMATE = _STATING_NONE.replace("diagram-type: archimate-layered", "diagram-type: c4-component")


def _setup(tmp_path: Path, content: str) -> Path:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    return path


def _applied(tmp_path: Path, content: str) -> str:
    path = _setup(tmp_path, content)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = ArchimateTypeBoxesStatedStep()
    step.apply(view, writer, step.detect(view))
    return path.read_text(encoding="utf-8")


def _frontmatter(text: str) -> dict:
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    return parse_yaml(reading.text)


def test_a_diagram_stating_no_switch_states_automatic_and_no_other_byte(tmp_path: Path) -> None:
    assert _applied(tmp_path, _STATING_NONE) == _STATING_NONE.replace(
        "diagram-type: archimate-layered\n",
        "diagram-type: archimate-layered\nrendering-options:\n  type_boxes: automatic\n",
    )


def test_a_diagram_stating_other_options_keeps_them(tmp_path: Path) -> None:
    assert stated_options(_frontmatter(_applied(tmp_path, _STATING_ANOTHER))) == {
        "direction": "left_to_right", "type_boxes": "automatic",
    }


@pytest.mark.parametrize("content", [_STATING_ON, _STATING_OFF], ids=["on", "off"])
def test_a_diagram_stating_the_switch_either_way_keeps_it(tmp_path: Path, content: str) -> None:
    _setup(tmp_path, content)

    assert ArchimateTypeBoxesStatedStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []
    assert _applied(tmp_path, content) == content


@pytest.mark.parametrize("content", [_RULED, _NOT_ARCHIMATE], ids=["ruled-grouping", "c4"])
def test_a_ruled_grouping_or_another_type_is_left_alone(tmp_path: Path, content: str) -> None:
    _setup(tmp_path, content)

    assert ArchimateTypeBoxesStatedStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_upgraded_with_every_step_a_ruled_diagram_states_own(tmp_path: Path) -> None:
    path = _setup(tmp_path, _RULED)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    apply_repository(view, writer, registry=build_registry(), software_version="0.0.0-test")

    assert stated_options(_frontmatter(path.read_text(encoding="utf-8")))["type_boxes"] == "own"


def _type_boxes(body: str) -> list[str]:
    return [alias for alias in re.findall(r" as (\w+) \{", body) if box_kind(alias, element_aliases=()) is BoxKind.TYPE]


def test_the_upgraded_diagram_draws_the_type_boxes_it_drew_before(tmp_path: Path) -> None:
    """The pair: what the step writes, the renderer reads back as computed type boxes. Without it, the same
    diagram now draws none."""
    fm = _frontmatter(_applied(tmp_path, _STATING_NONE))

    def body(options: dict[str, str]) -> str:
        with warnings.catch_warnings():
            # The largest scene is past the size the generator warns at, which is why it is a scene.
            warnings.simplefilter("ignore", UserWarning)
            return _bodies(options)

    def _bodies(options: dict[str, str]) -> str:
        return "".join(
            generate_puml_body(
                scene.name, list(scene.entities), list(scene.connections), diagram_type=DIAGRAM_TYPE,
                **{**scene.statements, "rendering_options": options},  # type: ignore[arg-type]
            )
            for scene in SCENES if not scene.statements.get("authored_groupings")
        )

    assert _type_boxes(body(stated_options(fm))) != []
    assert _type_boxes(body({})) == [], "a diagram stating nothing draws no type box"


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    _setup(tmp_path, _STATING_NONE)
    registry = StepRegistry()
    registry.register(ArchimateTypeBoxesStatedStep())
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    first = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")
    second = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")

    assert first.applied_steps_after == ("d22-archimate-type-boxes-stated",)
    assert second.results == ()


def test_step_conformance_harness(tmp_path: Path) -> None:
    _setup(tmp_path, _STATING_NONE)

    assert_step_preserves_unknown_content(
        ArchimateTypeBoxesStatedStep(),
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        location=_REL,
        unknown_marker="extra-unknown-field: keep-me",
    )
