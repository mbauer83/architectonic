"""The commands the activity canvas makes to insert a step into a flow are ones the declaration accepts (AC-8, AC-11).

A "+" on a flow `a1 → a2` disconnects that flow and creates the new step with a flow in from `a1` and on to `a2` —
in that order: a step has at most one way on, so creating first would give `a1` a second flow, which is refused. A
decision dropped there starts with two empty arms meeting at `a2`, which the renderer draws as an `if` whose arms are
empty and meet after its `endif`.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from src.diagram_types.activity import module as activity
from src.diagram_types.activity.renderer import ActivityPumlRenderer
from src.domain.diagrams.structure.commands import (
    ConnectParts,
    CreatePart,
    DisconnectParts,
    EditPart,
    EndLink,
    MovePart,
    PartCommand,
    RemovePart,
)
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.part_commands import Applied, StructureRefusal, apply_command


def _applied(content: DiagramContent, commands: Sequence[PartCommand]) -> DiagramContent | StructureRefusal:
    for command in commands:
        outcome = apply_command(content, activity.structure, command)
        if isinstance(outcome, StructureRefusal):
            return outcome
        assert isinstance(outcome, Applied)
        content = outcome.content
    return content


def _chain() -> DiagramContent:
    built = _applied(DiagramContent(), [
        CreatePart("you", "swimlane", {"label": "You"}), CreatePart("sys", "swimlane", {"label": "System"}),
        CreatePart("a1", "action", {"label": "Ask"}, (EndLink("step-in-lane", "you", "a1-lane"),)),
        CreatePart("a2", "action", {"label": "Check"}, (EndLink("step-in-lane", "sys", "a2-lane"),)),
        ConnectParts("f", "step-flow", "a1", "a2"),
    ])
    assert isinstance(built, DiagramContent)
    return built


def _insert(kind: str, fields: dict[str, object], onward: tuple[EndLink, ...]) -> CreatePart:
    return CreatePart("n", kind, fields, (
        EndLink("step-in-lane", "sys", "n-lane"), EndLink("step-flow", "a1", "n-in", "in"), *onward))


def test_an_action_is_spliced_in_once_the_flow_it_replaces_is_disconnected() -> None:
    after = _applied(_chain(), [DisconnectParts("f"), _insert("action", {"label": ""},
                                                             (EndLink("step-flow", "a2", "n-out"),))])

    assert isinstance(after, DiagramContent)
    assert {(link.source, link.target) for link in after.links if link.connection_type == "step-flow"} == {
        ("a1", "n"), ("n", "a2")}


def test_creating_before_disconnecting_gives_the_source_a_second_way_on_and_is_refused() -> None:
    refused = _applied(_chain(), [_insert("action", {"label": ""}, (EndLink("step-flow", "a2", "n-out"),)),
                                  DisconnectParts("f")])

    assert isinstance(refused, StructureRefusal)


def test_a_decision_dropped_on_a_flow_has_two_empty_arms_meeting_where_the_flow_went() -> None:
    after = _applied(_chain(), [DisconnectParts("f"), _insert(
        "decision", {"condition": "", "then_label": "", "else_label": ""},
        (EndLink("step-then", "a2", "n-then"), EndLink("step-else", "a2", "n-else")))])
    assert isinstance(after, DiagramContent)
    entities: dict[str, list[dict[str, object]]] = {}
    for node in after.nodes:
        entities.setdefault(node.kind, []).append({"id": node.id, **node.fields})
    links: list[dict[str, object]] = [
        {"id": link.id, "conn_type": link.connection_type, "source": link.source, "target": link.target}
        for link in after.links]

    body = ActivityPumlRenderer({}).render_body("d", [], [], "activity", Path("/tmp"),
                                                diagram_entities=entities, diagram_connections=links)

    assert "then ()\nelse ()\nendif\n" in body
    assert body.count(":[[arch://a2 Check]];") == 1


def test_a_decision_made_a_switch_takes_its_place_with_a_case_per_arm() -> None:
    """AC-12: the canvas lets the decision's connections go, makes the switch in its place, then removes it."""
    decided = _applied(_chain(), [DisconnectParts("f"), _insert(
        "decision", {"condition": "fresh", "then_label": "yes", "else_label": ""},
        (EndLink("step-then", "a2", "n-then"), EndLink("step-else", "a2", "n-else"))),
        CreatePart("memo", "note", {"text": "why"}, (EndLink("step-note-of", "n", "memo-of"),)),
        CreatePart("p", "partition", {"label": "P"}, (EndLink("step-contains", "n", "p-n", "out"),))])
    assert isinstance(decided, DiagramContent)

    after = _applied(decided, [
        *(DisconnectParts(link) for link in ("n-in", "n-then", "n-else")),
        CreatePart("s", "switch", {"expression": "fresh"}, (
            EndLink("step-in-lane", "sys", "s-out0"), EndLink("step-contains", "p", "s-in1", "in"),
            EndLink("step-flow", "a1", "s-in2", "in"),
            EndLink("step-case", "a2", "s-case1"), EndLink("step-case", "a2", "s-case2"))),
        EditPart("s-case1", {"label": "yes"}), MovePart("memo", ends=(EndLink("step-note-of", "s", "s-note"),)),
        RemovePart("n"),
    ])

    assert isinstance(after, DiagramContent)
    assert {"n"} & {node.id for node in after.nodes} == set()
    assert sorted((link.connection_type, link.source, link.target) for link in after.links
                  if "s" in (link.source, link.target)) == [
        ("step-case", "s", "a2"), ("step-case", "s", "a2"), ("step-contains", "p", "s"), ("step-flow", "a1", "s"),
        ("step-in-lane", "s", "sys"), ("step-note-of", "memo", "s")]
