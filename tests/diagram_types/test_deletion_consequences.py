"""What a deletion takes with it, joins up, re-anchors or waits for — per the owner's decisions.

Q1 a lane holding steps is deleted only once they move; Q6 a step in a plain chain is joined to its
successor, any other shape leaves loose ends; S16 a lifeline takes its messages and the notes only it
carries, and fragments re-anchor; Q10 a classifier typing attributes waits for clear or retarget, and
an attribute leaves the keys that named it.
"""

from __future__ import annotations

from collections.abc import Sequence

from src.diagram_types.activity import module as activity
from src.diagram_types.datatype import module as datatype
from src.diagram_types.sequence import module as sequence
from src.domain.diagrams.structure.commands import (
    ConnectParts,
    CreatePart,
    CreateSubpart,
    EndLink,
    PartCommand,
    RemovePart,
    RemoveSubpart,
)
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.deletion import (
    Blocked,
    ClearReferences,
    Consequences,
    KeepArm,
    MoveHeldTo,
    RemoveArms,
    RetargetReferences,
    consequences,
)
from src.domain.diagrams.structure.part_commands import Applied, StructureRefusal, apply_command
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule


def _built(module: DiagramTypeModule, commands: Sequence[PartCommand]) -> DiagramContent:
    content = DiagramContent()
    for command in commands:
        outcome = apply_command(content, module.structure, command)
        assert isinstance(outcome, Applied), (command, outcome)
        content = outcome.content
    return content


def _action(node_id: str, lane: str = "you") -> CreatePart:
    return CreatePart(node_id, "action", {"label": node_id}, (EndLink("step-in-lane", lane, f"{node_id}-lane"),))


def _chain() -> DiagramContent:
    return _built(activity, [
        CreatePart("you", "swimlane", {"label": "You"}), CreatePart("sys", "swimlane", {"label": "System"}),
        _action("a1"), _action("a2"), _action("a3"),
        ConnectParts("f1", "step-flow", "a1", "a2"), ConnectParts("f2", "step-flow", "a2", "a3"),
    ])


def test_q6_a_step_in_a_plain_chain_is_joined_to_its_successor() -> None:
    outcome = consequences(_chain(), activity.structure, "a2")

    assert isinstance(outcome, Consequences)
    assert outcome.joined == ("f1",) and outcome.loose_ends == ()
    joined = outcome.content.link("f1")
    assert joined is not None and (joined.source, joined.target) == ("a1", "a3")
    assert outcome.content.link("f2") is None and outcome.content.node("a2") is None


def _decision() -> DiagramContent:
    """a1 → d, d then t1 → t2, d else e, d → after."""
    return _built(activity, [
        CreatePart("you", "swimlane", {"label": "You"}), _action("a1"), _action("t1"), _action("t2"),
        _action("e"), _action("after"),
        CreatePart("d", "decision", {"condition": "?", "then_label": "y", "else_label": "n"},
                   (EndLink("step-in-lane", "you", "dl"), EndLink("step-then", "t1", "dt"),
                    EndLink("step-else", "e", "de"))),
        ConnectParts("f", "step-flow", "a1", "d"), ConnectParts("ft", "step-flow", "t1", "t2"),
        ConnectParts("fd", "step-flow", "d", "after"),
        CreatePart("n", "note", {"text": "t"}, (EndLink("step-note-of", "e", "nl"),)),
    ])


def test_q7_a_decision_with_steps_in_its_arms_waits_for_a_choice() -> None:
    blocked = consequences(_decision(), activity.structure, "d")

    assert isinstance(blocked, Blocked) and blocked.code == "E447"
    assert blocked.holding == ("dt", "de") and blocked.resolutions == ("keep-arm", "remove-arms")


def test_q7_keeping_the_then_arm_puts_it_inline_and_takes_the_other_arm() -> None:
    outcome = consequences(_decision(), activity.structure, "d", KeepArm("dt"))

    assert isinstance(outcome, Consequences)
    assert set(outcome.removed) == {"d", "e", "n"} and outcome.loose_ends == ()
    flows = {(link.source, link.target) for link in outcome.content.links if link.connection_type == "step-flow"}
    assert flows == {("a1", "t1"), ("t1", "t2"), ("t2", "after")}


def test_q7_removing_the_arms_takes_their_steps_and_joins_the_flow() -> None:
    outcome = consequences(_decision(), activity.structure, "d", RemoveArms())

    assert isinstance(outcome, Consequences)
    assert set(outcome.removed) == {"d", "t1", "t2", "e", "n"} and outcome.loose_ends == ()
    flows = {(link.source, link.target) for link in outcome.content.links if link.connection_type == "step-flow"}
    assert flows == {("a1", "after")}


def _grouped() -> DiagramContent:
    """a1 → in1 → in2 → after, with in1 and in2 grouped in partition p (finding 8)."""
    return _built(activity, [
        CreatePart("you", "swimlane", {"label": "You"}), _action("a1"), _action("in1"), _action("in2"),
        _action("after"),
        ConnectParts("f", "step-flow", "a1", "in1"), ConnectParts("fi", "step-flow", "in1", "in2"),
        ConnectParts("fa", "step-flow", "in2", "after"),
        CreatePart("p", "partition", {"label": "P"},
                   (EndLink("step-contains", "in1", "pc1"), EndLink("step-contains", "in2", "pc2"))),
    ])


def test_removing_a_partition_ungroups_its_steps_and_leaves_the_flow() -> None:
    outcome = consequences(_grouped(), activity.structure, "p")

    assert isinstance(outcome, Consequences) and outcome.removed == ("p",)
    flows = {(link.source, link.target) for link in outcome.content.links if link.connection_type == "step-flow"}
    assert flows == {("a1", "in1"), ("in1", "in2"), ("in2", "after")}


def test_finding_8_a_flow_from_or_to_a_partition_is_refused() -> None:
    """A partition groups steps; no flow edge starts or ends at one (UML 2.5.1 §15.6)."""
    for command in (ConnectParts("x", "step-flow", "p", "after"), ConnectParts("y", "step-flow", "a1", "p")):
        assert isinstance(apply_command(_grouped(), activity.structure, command), StructureRefusal), command


def test_q6_the_first_or_last_step_leaves_no_loose_end() -> None:
    """Nothing is on the other side to join, so the flow simply starts or ends one step sooner."""
    first, last = (consequences(_chain(), activity.structure, step) for step in ("a1", "a3"))

    assert isinstance(first, Consequences) and isinstance(last, Consequences)
    assert first.loose_ends == () and last.loose_ends == ()


def test_q1_a_lane_holding_steps_waits_until_they_move() -> None:
    blocked = consequences(_chain(), activity.structure, "you")

    assert isinstance(blocked, Blocked) and blocked.code == "E447"
    assert set(blocked.holding) == {"a1", "a2", "a3"} and blocked.resolutions == ("move-held",)

    moved = consequences(_chain(), activity.structure, "you", MoveHeldTo("sys"))

    assert isinstance(moved, Consequences)
    assert {link.target for link in moved.content.links if link.connection_type == "step-in-lane"} == {"sys"}


def test_a_note_goes_with_its_step() -> None:
    content = _built(activity, [CreatePart("you", "swimlane", {"label": "You"}), _action("a1"),
                                CreatePart("n", "note", {"text": "t"}, (EndLink("step-note-of", "a1", "nl"),))])

    outcome = consequences(content, activity.structure, "a1")

    assert isinstance(outcome, Consequences) and set(outcome.removed) == {"a1", "n"}


def _sequence() -> DiagramContent:
    def message(node_id: str, sender: str, receiver: str) -> CreatePart:
        return CreatePart(node_id, "message", {"arrow": "sync"}, (
            EndLink("seq-from", sender, f"{node_id}f"), EndLink("seq-to", receiver, f"{node_id}t")))

    return _built(sequence, [
        *(CreatePart(node_id, "lifeline", {"label": node_id}) for node_id in ("a", "b", "q")),
        message("m1", "a", "b"), message("m2", "b", "q"), message("m3", "a", "b"),
        CreatePart("g", "grouping", {"kind": "loop", "operands": [{"start_message_id": "m1", "end_message_id": "m2"}]}),
        CreatePart("only-q", "note", {"text": "t", "placement": "over", "lifeline_ids": ["q"]}),
        CreatePart("q-and-a", "note", {"text": "t", "placement": "over", "lifeline_ids": ["q", "a"],
                                       "after_message_id": "m2"}),
    ])


def test_s16_a_lifeline_takes_its_messages_and_the_notes_only_it_carries() -> None:
    outcome = consequences(_sequence(), sequence.structure, "q")

    assert isinstance(outcome, Consequences)
    assert set(outcome.removed) == {"q", "m2", "only-q"}
    kept_note = outcome.content.node("q-and-a")
    assert kept_note is not None
    assert kept_note.fields["lifeline_ids"] == ["a"] and kept_note.fields["after_message_id"] == "m1"
    grouping = outcome.content.node("g")
    assert grouping is not None
    assert grouping.fields["operands"] == [{"start_message_id": "m1", "end_message_id": "m1"}]


def test_a_fragment_left_with_no_message_goes() -> None:
    outcome = consequences(_sequence(), sequence.structure, "b")

    assert isinstance(outcome, Consequences)
    assert {"m1", "m2", "m3", "g"} <= set(outcome.removed)
    assert outcome.content.node("g") is None


def _typed() -> DiagramContent:
    return _built(datatype, [
        CreatePart("money", "classifier", {"label": "Money", "classifier_kind": "datatype"}),
        CreatePart("amount", "classifier", {"label": "Amount", "classifier_kind": "datatype"}),
        CreatePart("order", "classifier", {"label": "Order", "classifier_kind": "class", "identity": ["a1"]}),
        CreateSubpart("order", "attributes",
                      {"id": "a1", "name": "total", "type": {"kind": "classifier", "id": "money"}}),
    ])


def test_q10_a_classifier_typing_attributes_waits_for_clear_or_retarget() -> None:
    blocked = consequences(_typed(), datatype.structure, "money")

    assert isinstance(blocked, Blocked)
    assert blocked.holding == ("order",) and blocked.resolutions == ("clear-references", "retarget-references")

    cleared = consequences(_typed(), datatype.structure, "money", ClearReferences())
    retyped = consequences(_typed(), datatype.structure, "money", RetargetReferences("amount"))

    assert isinstance(cleared, Consequences) and isinstance(retyped, Consequences)
    assert cleared.content.node("order").fields["attributes"] == [{"id": "a1", "name": "total"}]  # type: ignore[union-attr]
    assert retyped.content.node("order").fields["attributes"][0]["type"] == {  # type: ignore[union-attr,index]
        "kind": "classifier", "id": "amount"}


def test_q10_an_attribute_leaves_the_keys_that_named_it_and_says_so() -> None:
    outcome = apply_command(_typed(), datatype.structure, RemoveSubpart("order", "attributes", "a1"))

    assert isinstance(outcome, Applied)
    assert outcome.content.node("order").fields["identity"] == []  # type: ignore[union-attr]
    assert outcome.notices == ("'a1' was also removed from identity of classifier 'order'",)


def test_a_refused_deletion_is_a_refused_command_with_its_choices() -> None:
    refusal = apply_command(_chain(), activity.structure, RemovePart("you"))

    assert isinstance(refusal, StructureRefusal) and refusal.code == "E447"
    assert "move-held" in refusal.reason
