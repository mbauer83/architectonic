"""What the canvas is offered, and how the verifier reports declared structure over stored content."""

from __future__ import annotations

from pathlib import Path

from src.application.verification._structure_rules import check_declared_structure
from src.application.verification.artifact_verifier_types import VerificationResult
from src.diagram_types.activity import module as activity
from src.diagram_types.c4.container import module as c4_container
from src.diagram_types.sequence import module as sequence
from src.domain.diagrams.structure.commands import ConnectParts, CreatePart, EndLink
from src.domain.diagrams.structure.content import DiagramContent, diagram_content
from src.domain.diagrams.structure.offers import Disabled, Enabled, offer, palette_offer


def test_the_palette_shows_a_step_disabled_until_a_lane_exists_and_says_which() -> None:
    disabled = palette_offer(DiagramContent(), activity.structure, "action")

    assert isinstance(disabled, Disabled)
    assert disabled.reason == "each action lives in a swimlane"
    assert disabled.prerequisite is not None and disabled.prerequisite.kind == "swimlane"
    with_lane = diagram_content({"swimlane": [{"id": "you"}]}, [])
    assert palette_offer(with_lane, activity.structure, "action") == Enabled()


def test_a_grouping_of_steps_waits_for_a_step_as_a_placed_note_does() -> None:
    """A span counts as a prerequisite as a placement does, and a bound to a class of kinds is met by any."""
    lanes_only = diagram_content({"swimlane": [{"id": "you"}, {"id": "sys"}]}, [])

    partition, note = (palette_offer(lanes_only, activity.structure, kind) for kind in ("partition", "note"))

    assert isinstance(partition, Disabled) and partition.reason.startswith("each partition groups a ")
    assert isinstance(note, Disabled) and note.reason.startswith("each note lives in a ")
    with_a_decision = diagram_content({"swimlane": [{"id": "you"}], "decision": [{"id": "d"}]}, [])
    assert palette_offer(with_a_decision, activity.structure, "partition") == Enabled()
    assert palette_offer(with_a_decision, activity.structure, "note") == Enabled()


def test_a_connect_target_is_offered_only_where_the_command_would_be_accepted() -> None:
    content = diagram_content(
        {"swimlane": [{"id": "you"}, {"id": "sys"}], "action": [{"id": "a"}, {"id": "b"}, {"id": "c"}]},
        [{"id": f"{s}l", "conn_type": "step-in-lane", "source": s, "target": "you"} for s in "abc"]
        + [{"id": "f", "conn_type": "step-flow", "source": "a", "target": "b"}],
    )

    assert offer(content, activity.structure, ConnectParts("g", "step-flow", "b", "c")) == Enabled()
    second = offer(content, activity.structure, ConnectParts("g", "step-flow", "a", "c"))
    assert isinstance(second, Disabled) and second.code == "E431"


def test_a_message_s_sorts_are_offered_by_the_rules() -> None:
    content = diagram_content(
        {"lifeline": [{"id": "a"}, {"id": "b"}], "message": [{"id": "m1", "arrow": "sync"}]},
        [{"id": "f", "conn_type": "seq-from", "source": "m1", "target": "a"},
         {"id": "t", "conn_type": "seq-to", "source": "m1", "target": "b"}],
    )

    def create(arrow: str) -> CreatePart:
        ends = (EndLink("seq-from", "a", "f2"), EndLink("seq-to", "b", "t2"))
        return CreatePart("m2", "message", {"arrow": arrow}, ends)

    assert offer(content, sequence.structure, create("async")) == Enabled()
    assert isinstance(offer(content, sequence.structure, create("create")), Disabled)


def test_stored_content_reports_a_refusing_rule_as_a_warning() -> None:
    result = VerificationResult(path=Path("d.puml"), file_type="diagram")
    frontmatter = {
        "diagram-entities": {"swimlane": [{"id": "you"}], "action": [{"id": "a", "label": "A"}]},
        "connections": [],
    }

    check_declared_structure(activity, frontmatter, result, "d.puml")

    assert {(issue.severity, issue.code) for issue in result.issues} == {("warning", "W430"), ("warning", "W434")}
    assert result.valid


def test_a_type_that_declares_no_structure_reports_nothing() -> None:
    result = VerificationResult(path=Path("d.puml"), file_type="diagram")

    check_declared_structure(c4_container, {"diagram-entities": {"x": [{"id": "y"}]}}, result, "d.puml")

    assert result.issues == []
