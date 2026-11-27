"""The sequence `deactivate_target` → `deactivate_source` rename (Q4): detect, apply, scope, idempotence.

0.12 wrote the former key; 0.13 reads only the new one, so a stored message must be renamed or it
stops closing the sender's activation. Rewritten as a token inside the frontmatter only.
"""

from __future__ import annotations

from pathlib import Path

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.steps.sequence_deactivate_source_rename import (
    SequenceDeactivateSourceRenameStep,
)
from src.domain.repository.frontmatter import Frontmatter, read_frontmatter
from src.domain.yaml_documents import parse_yaml
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_REL = "diagram-catalog/diagrams/SEQ@1.abc.s1.puml"
_SEQUENCE = """\
---
artifact-id: SEQ@1.abc.s1
artifact-type: diagram
name: S1
diagram-type: sequence
diagram-entities:
  lifeline:
  - id: a
  - id: b
  message:
  - id: m1
    activate_target: true
  - id: m2
    arrow: reply
    deactivate_target: true
extra-unknown-field: keep-me
---
@startuml s1
a -> b ++: m1
' deactivate_target: a comment in the body is not frontmatter
@enduml
"""


def _setup(tmp_path: Path, content: str = _SEQUENCE) -> Path:
    path = tmp_path / _REL
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    return path


def _frontmatter(text: str) -> dict:
    reading = read_frontmatter(text)
    assert isinstance(reading, Frontmatter)
    return parse_yaml(reading.text)


def test_a_sequence_message_with_the_former_key_is_found(tmp_path: Path) -> None:
    _setup(tmp_path)

    (finding,) = SequenceDeactivateSourceRenameStep().detect(FilesystemRepoUpgradeView(tmp_path))

    assert finding.auto_migratable and finding.location == _REL
    assert "1 sequence message use" in finding.description


def test_another_diagram_type_is_left_alone(tmp_path: Path) -> None:
    _setup(tmp_path, _SEQUENCE.replace("diagram-type: sequence", "diagram-type: activity"))

    assert SequenceDeactivateSourceRenameStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []


def test_applying_renames_the_key_in_the_frontmatter_only(tmp_path: Path) -> None:
    path = _setup(tmp_path)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = SequenceDeactivateSourceRenameStep()

    step.apply(view, writer, step.detect(view))

    rewritten = path.read_text(encoding="utf-8")
    messages = _frontmatter(rewritten)["diagram-entities"]["message"]
    assert messages[1] == {"id": "m2", "arrow": "reply", "deactivate_source": True}
    assert messages[0] == {"id": "m1", "activate_target": True}
    assert "' deactivate_target: a comment in the body is not frontmatter" in rewritten


def test_applying_twice_finds_nothing_the_second_time(tmp_path: Path) -> None:
    _setup(tmp_path)
    registry = StepRegistry()
    registry.register(SequenceDeactivateSourceRenameStep())
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)

    first = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")
    second = apply_repository(view, writer, registry=registry, software_version="0.0.0-test")

    assert first.applied_steps_after == ("d16-sequence-deactivate-source",)
    assert second.results == ()


def test_the_renamed_message_closes_the_activation_the_renderer_draws_closing(tmp_path: Path) -> None:
    """The migrated file renders the `--` the former key meant."""
    from src.diagram_types.sequence.renderer import SequencePumlRenderer  # noqa: PLC0415

    path = _setup(tmp_path)
    view, writer = FilesystemRepoUpgradeView(tmp_path), FilesystemRepoUpgradeWriter(tmp_path)
    step = SequenceDeactivateSourceRenameStep()
    step.apply(view, writer, step.detect(view))
    entities = _frontmatter(path.read_text(encoding="utf-8"))["diagram-entities"]
    connections = [
        {"id": "f1", "conn_type": "seq-from", "source": "m1", "target": "a"},
        {"id": "t1", "conn_type": "seq-to", "source": "m1", "target": "b"},
        {"id": "f2", "conn_type": "seq-from", "source": "m2", "target": "b"},
        {"id": "t2", "conn_type": "seq-to", "source": "m2", "target": "a"},
    ]

    body = SequencePumlRenderer({}).render_body(
        "S1", [], [], "sequence", tmp_path, diagram_entities=entities, diagram_connections=connections,
    )

    assert "b --> a --: " in body


def test_step_conformance_harness(tmp_path: Path) -> None:
    _setup(tmp_path)

    assert_step_preserves_unknown_content(
        SequenceDeactivateSourceRenameStep(),
        FilesystemRepoUpgradeView(tmp_path),
        FilesystemRepoUpgradeWriter(tmp_path),
        location=_REL,
        unknown_marker="extra-unknown-field: keep-me",
    )
