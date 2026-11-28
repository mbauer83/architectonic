"""A canvas session over an activity diagram is judged by W049 and W050, as the verifier judges the stored diagram.

The structure declares both as module rules (CC-B7): the session's dry run (`parts/preview`) returns their findings,
and the canvas marks them amber. Until the module supplied their checks, a session could draw a returning flow the
picture cannot express and be told nothing. The checks ask the verifier's own functions, so both carry one wording.
"""

from __future__ import annotations

from typing import Any

from src.diagram_types.activity import module as activity
from src.diagram_types.activity._contributions import CYCLE_REFUSAL_CONTRIBUTION
from src.domain.diagrams.structure.content import diagram_content
from src.domain.diagrams.structure.evaluation import findings


def _edge(kind: str, source: str, target: str) -> dict[str, str]:
    return {"id": f"{kind}-{source}-{target}", "conn_type": kind, "source": source, "target": target}


_ENTITIES: dict[str, Any] = {
    "swimlane": [{"id": "you", "label": "You"}],
    "action": [{"id": one, "label": one} for one in ("start", "attempt", "wait", "log", "done")],
    "decision": [{"id": "ok", "condition": "ok", "then_label": "", "else_label": ""}],
}
#: Two steps on the way back: PlantUML draws only the last `backward:` line, so the renderer refuses the loop.
_TWO_BACK = [
    *(_edge("step-in-lane", one, "you") for one in ("start", "attempt", "wait", "log", "done", "ok")),
    _edge("step-flow", "start", "attempt"), _edge("step-flow", "attempt", "ok"), _edge("step-then", "ok", "done"),
    _edge("step-else", "ok", "wait"), _edge("step-flow", "wait", "log"), _edge("step-flow", "log", "attempt"),
]


def test_the_module_supplies_the_checks_its_structure_names() -> None:
    assert {"W049", "W050"} <= set(activity.structure_checks())


def test_a_session_drawing_a_returning_flow_it_cannot_express_is_told_w049() -> None:
    found = findings(diagram_content(_ENTITIES, _TWO_BACK), activity.structure, activity.structure_checks())

    assert [(one.code, one.severity) for one in found if one.code == "W049"] == [("W049", "warning")]


def test_the_session_and_the_verifier_say_the_same_words() -> None:
    from types import SimpleNamespace  # noqa: PLC0415

    result = SimpleNamespace(issues=[])
    CYCLE_REFUSAL_CONTRIBUTION.run(None, SimpleNamespace(  # type: ignore[arg-type]
        fm={"diagram-entities": _ENTITIES, "connections": _TWO_BACK}, loc="here"), result)
    session = findings(diagram_content(_ENTITIES, _TWO_BACK), activity.structure, activity.structure_checks())

    assert [one.message for one in session if one.code == "W049"] == [issue.message for issue in result.issues]


def test_a_flow_the_drawing_expresses_gives_neither() -> None:
    plain = [_edge("step-in-lane", one, "you") for one in ("start", "done")] + [_edge("step-flow", "start", "done")]

    found = findings(diagram_content(_ENTITIES, plain), activity.structure, activity.structure_checks())

    assert {one.code for one in found} & {"W049", "W050"} == set()
