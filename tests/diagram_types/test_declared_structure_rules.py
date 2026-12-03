"""The three types' catalogued rules hold through the part commands, as each type declares them.

One test per rule of PLAN-0.13.0 §2 that a command can break, named by its row (A1, S6, D8 …). The
rules are the types' declarations; the commands and the evaluator name no type. What a test here
proves is that the declaration says what the catalogue says.
"""

from __future__ import annotations

from collections.abc import Sequence

import pytest

from src.diagram_types.activity import module as activity
from src.diagram_types.datatype import module as datatype
from src.diagram_types.sequence import module as sequence
from src.domain.diagrams.structure.commands import (
    After,
    ConnectParts,
    CreatePart,
    CreateSubpart,
    EditPart,
    EndLink,
    PartCommand,
)
from src.domain.diagrams.structure.content import DiagramContent
from src.domain.diagrams.structure.evaluation import findings
from src.domain.diagrams.structure.facets import Undrawn
from src.domain.diagrams.structure.part_commands import Applied, StructureRefusal, apply_command
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule


def _built(module: DiagramTypeModule, commands: Sequence[PartCommand]) -> DiagramContent:
    content = DiagramContent()
    for command in commands:
        outcome = apply_command(content, module.structure, command, module.structure_checks())
        assert isinstance(outcome, Applied), (command, outcome)
        content = outcome.content
    return content


def _refusal(module: DiagramTypeModule, content: DiagramContent, command: PartCommand) -> StructureRefusal:
    outcome = apply_command(content, module.structure, command, module.structure_checks())
    assert isinstance(outcome, StructureRefusal), outcome
    return outcome


def _lanes() -> list[PartCommand]:
    return [CreatePart("you", "swimlane", {"label": "You"}), CreatePart("sys", "swimlane", {"label": "System"})]


def _action(node_id: str, lane: str = "you") -> CreatePart:
    return CreatePart(node_id, "action", {"label": node_id}, (EndLink("step-in-lane", lane, f"{node_id}-lane"),))


class TestActivity:
    def test_a1_a_step_outside_every_lane_is_refused_and_the_lane_is_the_prerequisite(self) -> None:
        refusal = _refusal(activity, DiagramContent(), CreatePart("a1", "action", {"label": "Ask"}))

        assert refusal.code == "E430"
        assert refusal.prerequisite is not None and refusal.prerequisite.kind == "swimlane"

    def test_a1_a_step_in_two_lanes_is_refused(self) -> None:
        content = _built(activity, [*_lanes(), _action("a1")])

        assert _refusal(activity, content, ConnectParts("x", "step-in-lane", "a1", "sys")).code == "E430"

    def test_a2_one_lane_is_a_warning_not_a_refusal(self) -> None:
        content = _built(activity, [CreatePart("you", "swimlane", {"label": "You"})])

        assert [f.code for f in findings(content, activity.structure)] == ["W434"]

    def test_a6_a_second_outgoing_flow_is_refused(self) -> None:
        content = _built(activity, [*_lanes(), _action("a1"), _action("a2"), _action("a3"),
                                    ConnectParts("f1", "step-flow", "a1", "a2")])

        assert _refusal(activity, content, ConnectParts("f2", "step-flow", "a1", "a3")).code == "E431"

    def test_a7_a_decision_waits_for_its_arms_without_refusing_the_command(self) -> None:
        content = _built(activity, [*_lanes(), CreatePart(
            "d1", "decision", {"condition": "Known?", "then_label": "yes", "else_label": "no"},
            (EndLink("step-in-lane", "you", "d1-lane"),))])

        assert {f.code for f in findings(content, activity.structure)} == {"E431"}
        assert all(f.nature == "gap" for f in findings(content, activity.structure))

    def test_a10_a_fork_waits_for_its_second_branch(self) -> None:
        content = _built(activity, [*_lanes(), _action("a1"), CreatePart(
            "f", "fork", {}, (EndLink("step-in-lane", "you", "f-lane"), EndLink("step-fork-branch", "a1", "b1")))])

        assert [(f.code, f.subjects) for f in findings(content, activity.structure)] == [("E431", ("f",))]

    def test_a16_two_lanes_of_one_name_are_a_warning(self) -> None:
        content = _built(activity, [*_lanes(), EditPart("sys", {"label": "You"})])

        assert "W445" in {f.code for f in findings(content, activity.structure)}

    def test_every_declared_construct_is_drawn_so_none_is_held_back(self) -> None:
        """Owner Q5: the activity notation gaps are closed — an end is created like any step."""
        content = _built(activity, _lanes())

        outcome = apply_command(content, activity.structure, CreatePart(
            "e", "end", {"end_kind": "stop"}, (EndLink("step-in-lane", "you", "e-lane"),)))

        assert isinstance(outcome, Applied), outcome
        assert not tuple(activity.structure.of_type(Undrawn))


def _lifelines(*ids: str) -> list[PartCommand]:
    return [CreatePart(node_id, "lifeline", {"label": node_id}) for node_id in ids]


def _message(node_id: str, sender: str, receiver: str, **fields: object) -> CreatePart:
    return CreatePart(node_id, "message", {"arrow": "sync", **fields}, (
        EndLink("seq-from", sender, f"{node_id}-from"), EndLink("seq-to", receiver, f"{node_id}-to")))


def _fragment(node_id: str, kind: str, *operands: tuple[str, str]) -> CreatePart:
    return CreatePart(node_id, "grouping", {"kind": kind, "operands": [
        {"start_message_id": first, "end_message_id": last} for first, last in operands]})


class TestSequence:
    def test_s1_a_message_needs_its_lifelines_first(self) -> None:
        refusal = _refusal(sequence, DiagramContent(), CreatePart("m1", "message", {"arrow": "sync"}))

        assert refusal.code == "E430"
        assert refusal.prerequisite is not None and refusal.prerequisite.kind == "lifeline"

    def test_s6_a_create_message_after_the_lifeline_s_first_event_is_refused(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), _message("m1", "a", "b")])

        assert _refusal(sequence, content, _message("m2", "a", "b", arrow="create")).code == "E438"

    def test_s7_a_message_after_the_lifeline_s_destruction_is_refused(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), _message("m1", "a", "b", arrow="destroy")])

        assert _refusal(sequence, content, _message("m2", "a", "b")).code == "E438"

    def test_s8_closing_an_activation_nothing_opened_is_refused(self) -> None:
        content = _built(sequence, _lifelines("a", "b"))

        assert _refusal(sequence, content, _message("m1", "a", "b", deactivate_source=True)).code == "E439"

    def test_s8_the_reply_closes_the_activation_its_call_opened(self) -> None:
        _built(sequence, [*_lifelines("a", "b"), _message("m1", "a", "b", activate_target=True),
                          _message("m2", "b", "a", arrow="reply", deactivate_source=True)])

    def test_s10_operands_that_cross_another_fragment_are_refused(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), *(_message(f"m{i}", "a", "b") for i in range(1, 5)),
                                    CreatePart("g1", "grouping", {"kind": "loop", "operands": [
                                        {"start_message_id": "m1", "end_message_id": "m2"}]})])

        crossing = CreatePart("g2", "grouping", {"kind": "opt", "operands": [
            {"start_message_id": "m2", "end_message_id": "m3"}]})

        assert _refusal(sequence, content, crossing).code == "E436"

    def test_s11_an_opt_with_two_operands_is_refused(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), _message("m1", "a", "b"), _message("m2", "a", "b")])

        two = CreatePart("g", "grouping", {"kind": "opt", "operands": [
            {"start_message_id": "m1", "end_message_id": "m1"}, {"start_message_id": "m2", "end_message_id": "m2"}]})

        assert _refusal(sequence, content, two).code == "E435"

    def test_s14_a_note_left_of_two_lifelines_is_refused(self) -> None:
        content = _built(sequence, _lifelines("a", "b"))

        note = CreatePart("n", "note", {"text": "t", "placement": "left_of", "lifeline_ids": ["a", "b"]})

        assert _refusal(sequence, content, note).code == "E437"

    def test_s9_a_reply_answering_no_call_is_advice(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), _message("m1", "b", "a", arrow="reply")])

        found = findings(content, sequence.structure, sequence.structure_checks())

        assert [(f.code, f.severity) for f in found] == [("A450", "advice")]

    def test_s9_each_operand_of_an_alternative_may_answer_the_call_made_before_it(self) -> None:
        """Read along the page, the first operand's reply consumed the call and the second's found none."""
        content = _built(sequence, [
            *_lifelines("client", "surface"),
            _message("m1", "client", "surface"),
            _message("m2", "surface", "client", arrow="reply"),
            _message("m3", "surface", "client", arrow="reply"),
            _fragment("g", "alt", ("m2", "m2"), ("m3", "m3")),
        ])

        assert self._advised(content) == []

    def test_s9_a_reply_after_an_alternative_that_answered_in_every_operand_is_advice(self) -> None:
        content = _built(sequence, [
            *_lifelines("client", "surface"),
            _message("m1", "client", "surface"),
            _message("m2", "surface", "client", arrow="reply"),
            _message("m3", "surface", "client", arrow="reply"),
            _message("m4", "surface", "client", arrow="reply"),
            _fragment("g", "alt", ("m2", "m2"), ("m3", "m3")),
        ])

        assert self._advised(content) == ["m4"]

    def test_s9_a_call_one_operand_leaves_open_may_be_answered_after_the_alternative(self) -> None:
        content = _built(sequence, [
            *_lifelines("client", "surface"),
            _message("m1", "client", "surface"),
            _message("m2", "surface", "client", arrow="reply"),
            _message("m3", "client", "surface", arrow="async"),
            _message("m4", "surface", "client", arrow="reply"),
            _fragment("g", "alt", ("m2", "m2"), ("m3", "m3")),
        ])

        assert self._advised(content) == []

    def test_s9_a_reply_inside_an_option_leaves_the_call_open_for_the_way_that_skips_it(self) -> None:
        content = _built(sequence, [
            *_lifelines("client", "surface"),
            _message("m1", "client", "surface"),
            _message("m2", "surface", "client", arrow="reply"),
            _message("m3", "surface", "client", arrow="reply"),
            _fragment("g", "opt", ("m2", "m2")),
        ])

        assert self._advised(content) == []

    def test_s9_an_alternative_inside_an_operand_starts_from_what_that_operand_left_open(self) -> None:
        """The outer alternative's second operand makes its own call; the inner one answers it twice,
        once per operand, and a third reply after it answers nothing."""
        content = _built(sequence, [
            *_lifelines("client", "surface"),
            _message("m1", "client", "surface"),
            _message("m2", "surface", "client", arrow="reply"),
            _message("m3", "client", "surface"),
            _message("m4", "surface", "client", arrow="reply"),
            _message("m5", "surface", "client", arrow="reply"),
            _message("m6", "surface", "client", arrow="reply"),
            _message("m7", "surface", "client", arrow="reply"),
            _fragment("outer", "alt", ("m2", "m2"), ("m3", "m7")),
            _fragment("inner", "alt", ("m4", "m4"), ("m5", "m5")),
        ])

        assert self._advised(content) == ["m7"]

    @staticmethod
    def _advised(content: DiagramContent) -> list[str]:
        found = findings(content, sequence.structure, sequence.structure_checks())
        assert {finding.code for finding in found} <= {"A450"}, found
        return [subject for finding in found for subject in finding.subjects]

    def test_a_message_inserted_between_two_is_ordered_there(self) -> None:
        content = _built(sequence, [*_lifelines("a", "b"), _message("m1", "a", "b"), _message("m3", "a", "b")])

        placed = apply_command(content, sequence.structure, CreatePart(
            "m2", "message", {}, (EndLink("seq-from", "a", "f2"), EndLink("seq-to", "b", "t2")), After("m1")))

        assert isinstance(placed, Applied)
        assert [node.id for node in placed.content.of_kind("message")] == ["m1", "m2", "m3"]


def _classifier(node_id: str, kind: str = "class", **fields: object) -> CreatePart:
    return CreatePart(node_id, "classifier", {"label": node_id, "classifier_kind": kind, **fields})


class TestDatatype:
    def test_d1_a_primitive_admits_no_attribute(self) -> None:
        content = _built(datatype, [_classifier("p", "primitive")])

        refusal = _refusal(datatype, content, CreateSubpart("p", "attributes", {"id": "a1", "name": "x"}))

        assert refusal.code == "E433"

    def test_d1_a_classifier_stating_no_kind_is_not_refused_its_attributes(self) -> None:
        """A missing kind is the required-field rule's warning; it does not also read as a primitive."""
        content = _built(datatype, [CreatePart("c", "classifier", {"label": "c"})])

        _built_after = _built(datatype, [CreatePart("c", "classifier", {"label": "c"}),
                                         CreateSubpart("c", "attributes", {"id": "a1", "name": "x"})])

        assert content.of_kind("classifier") and _built_after.of_kind("classifier")

    def test_d2_two_attributes_of_one_name_are_refused(self) -> None:
        content = _built(datatype, [_classifier("c"), CreateSubpart("c", "attributes", {"id": "a1", "name": "x"})])

        refusal = _refusal(datatype, content, CreateSubpart("c", "attributes", {"id": "a2", "name": "x"}))

        assert refusal.code == "E445"

    def test_d7_a_generalization_cycle_is_refused(self) -> None:
        content = _built(datatype, [_classifier("a"), _classifier("b"),
                                    ConnectParts("g1", "dt-generalization", "a", "b")])

        assert _refusal(datatype, content, ConnectParts("g2", "dt-generalization", "b", "a")).code == "E440"

    def test_d8_a_class_may_not_specialize_an_enumeration(self) -> None:
        content = _built(datatype, [_classifier("c"), _classifier("e", "enumeration")])

        assert _refusal(datatype, content, ConnectParts("g", "dt-generalization", "c", "e")).code == "E441"

    def test_d10_a_part_belongs_to_one_whole(self) -> None:
        content = _built(datatype, [_classifier("w1"), _classifier("w2"), _classifier("p"),
                                    ConnectParts("c1", "dt-composition", "w1", "p")])

        assert _refusal(datatype, content, ConnectParts("c2", "dt-composition", "w2", "p")).code == "E442"

    @pytest.mark.parametrize(("field", "value", "code"), [
        ("src_multiplicity", "0..*", "E443"),
        ("tgt_multiplicity", "3..1", "E444"),
    ])
    def test_d11_d12_relation_end_multiplicities(self, field: str, value: str, code: str) -> None:
        content = _built(datatype, [_classifier("w"), _classifier("p")])

        refusal = _refusal(datatype, content, ConnectParts("c", "dt-composition", "w", "p", {field: value}))

        assert refusal.code == code

    def test_a_relation_s_ends_are_edited_on_the_connection_itself(self) -> None:
        """The canvas edits a multiplicity or a role where it is stated: on the connection (DT-14, DT-15)."""
        content = _built(datatype, [_classifier("w"), _classifier("p"), ConnectParts("c", "dt-association", "w", "p"),
                                    EditPart("c", {"tgt_multiplicity": "0..*", "tgt_role": "parts"})])

        link = content.link("c")
        assert link is not None and dict(link.fields) == {"tgt_multiplicity": "0..*", "tgt_role": "parts"}

    def test_an_edited_end_is_held_to_the_rules_a_new_one_is(self) -> None:
        content = _built(datatype, [_classifier("w"), _classifier("p"), ConnectParts("c", "dt-composition", "w", "p")])

        assert _refusal(datatype, content, EditPart("c", {"src_multiplicity": "*"})).code == "E443"
