"""The shapes of content that per-test fixtures leave out, built once onto a copy of the self-model.

Each builder adds one shape, through the tools an author uses, and answers the ids it made. They draw
the same two elements of the model — a pair the self-model already draws on several diagrams — so a
flow that changes those two meets every shape at once:

* `sequence_with_occurrences` — a sequence diagram whose events are ordered occurrences: a lifeline
  created by its first event, activated, released and destroyed by its last;
* `derived_view` — a diagram that stores a view derivation, which a refresh re-runs;
* `laid_out` — a diagram an author arranged, whose layout block is stored beside its body;
* `hand_laid` — a diagram whose body an author wrote by hand (`manual-layout`), kept verbatim;
* `analyses_sharing_nodes` — the self-model's assurance seed in a scratch store, with two analyses
  that hold the same node, bound to one of the two elements.

None of them names live content: the pair is chosen by shape, and every id is answered by the write.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pydantic import TypeAdapter

from src.domain.artifact_id import stable_id
from src.infrastructure.diagram_layout_wire import ArrangeIntent
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp import context
from src.infrastructure.mcp.artifact_mcp.layout_tools import artifact_arrange_diagram
from src.infrastructure.write.artifact_write.parse_existing import parse_diagram_file
from tests.support.diagram_layout_pages import read_whole_layout

_INTENTS = TypeAdapter(list[ArrangeIntent])
#: What two elements of one type relate by in every ArchiMate layer, so the pair can always be joined.
_ASSOCIATION = "archimate-association"


@dataclass(frozen=True)
class AwkwardShapes:
    """What the builders made: the pair they draw, and the diagram of each shape."""

    pair: tuple[str, str]
    sequence: str
    derived: str
    laid_out: str
    hand_laid: str

    @property
    def diagrams(self) -> tuple[str, ...]:
        return tuple(d for d in (self.sequence, self.derived, self.laid_out, self.hand_laid) if d)


def drawn_pair(repo: Path) -> tuple[str, str]:
    """Two application components several diagrams already draw, the smallest such pair."""
    store = context.repo_cached(context.roots_key([repo]))
    drawn_on: dict[str, int] = {}
    for diagram in store.list_diagrams():
        for item in diagram.extra.get("entity-ids-used") or []:
            drawn_on[stable_id(str(item))] = drawn_on.get(stable_id(str(item)), 0) + 1
    components = sorted(
        (e for e in store.list_entities(artifact_type="application-component")
         if drawn_on.get(stable_id(e.artifact_id), 0) >= 2),
        key=lambda e: (drawn_on[stable_id(e.artifact_id)], e.artifact_id),
    )
    if len(components) < 2:
        raise LookupError("the self-model draws fewer than two application components on several diagrams")
    return components[0].artifact_id, components[1].artifact_id


def _written(answer: dict[str, object]) -> str:
    assert answer.get("wrote"), answer
    return str(answer["artifact_id"])


def sequence_with_occurrences(repo: Path, pair: tuple[str, str]) -> str:
    """A sequence diagram whose events are ordered occurrences: the second element's lifeline is created
    by the first event that reaches it, activated and released, and destroyed by the last."""
    first, second = pair
    lifelines = [
        {"id": "caller", "label": "Caller", "participant_type": "participant",
         "binding": {"target": {"entity_id": first}}},
        {"id": "callee", "label": "Callee", "participant_type": "participant",
         "binding": {"target": {"entity_id": second}}},
    ]
    messages = [
        {"id": "m1", "label": "start", "arrow": "create"},
        {"id": "m2", "label": "ask", "arrow": "sync", "activate_target": True},
        {"id": "m3", "label": "answer", "arrow": "reply", "deactivate_source": True},
        {"id": "m4", "label": "stop", "arrow": "destroy"},
    ]
    ends = [("m1", "caller", "callee"), ("m2", "caller", "callee"), ("m3", "callee", "caller"),
            ("m4", "caller", "callee")]
    connections = [
        {"id": f"{message}-{end}", "conn_type": f"seq-{end}", "source": message, "target": lifeline}
        for message, sender, receiver in ends
        for end, lifeline in (("from", sender), ("to", receiver))
    ]
    return _written(mcp.artifact_create_diagram(
        diagram_type="sequence", name="Awkward: a lifeline created and destroyed",
        diagram_entities={"lifeline": lifelines, "message": messages}, diagram_connections=connections,
        dry_run=False, repo_root=str(repo),
    ))


def derived_view(repo: Path, pair: tuple[str, str]) -> str:
    """A diagram of the pair that stores a view derivation, as the viewpoint execution writes one."""
    derivation = {
        "id": "scope", "strategy": "viewpoint_execution", "strategy_version": 1,
        "source_model_snapshot": {"repo_scope": "engagement"}, "parameters": {"query": {}},
    }
    return _written(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Awkward: a derived view", entity_ids=list(pair),
        view_derivations=[derivation], dry_run=False, repo_root=str(repo),
    ))


def _related(repo: Path, pair: tuple[str, str]) -> None:
    joined = mcp.artifact_add_connection(
        source_entity=pair[0], connection_type=_ASSOCIATION, target_entity=pair[1], dry_run=False,
        repo_root=str(repo),
    )
    assert joined.get("wrote"), joined


def laid_out(repo: Path, pair: tuple[str, str]) -> str:
    """A diagram of the pair whose layout an author arranged, stored as its layout block."""
    diagram = _written(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Awkward: arranged", entity_ids=list(pair),
        dry_run=False, repo_root=str(repo),
    ))
    keys = [str(row["key"]) for row in read_whole_layout(diagram, repo_root=str(repo))["elements"]]
    arranged = artifact_arrange_diagram(
        artifact_id=diagram, dry_run=False, repo_root=str(repo),
        intents=_INTENTS.validate_python([{"intent": "align", "keys": keys[:2], "edge": "top"}]),
    )
    assert arranged["wrote"], arranged
    return diagram


def hand_laid(repo: Path, pair: tuple[str, str]) -> str:
    """A diagram of the pair whose body an author wrote by hand (`manual-layout`): the generated body,
    turned left to right, which a sync keeps verbatim."""
    diagram = _written(mcp.artifact_create_diagram(
        diagram_type="archimate-application", name="Awkward: laid out by hand", entity_ids=list(pair),
        dry_run=False, repo_root=str(repo),
    ))
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{diagram}.puml"))
    body = parse_diagram_file(path).puml_body
    lines = body.splitlines()
    title_at = next(index for index, line in enumerate(lines) if line.startswith("title "))
    turned = "\n".join([*lines[: title_at + 1], "left to right direction", *lines[title_at + 1 :]]) + "\n"
    _written(mcp.artifact_edit_diagram(
        artifact_id=diagram, puml=turned, manual_layout=True, dry_run=False, repo_root=str(repo),
    ))
    return diagram


def build_awkward_shapes(repo: Path, *, drawable: bool) -> AwkwardShapes:
    """Every repository shape above, drawn over one pair of the copy's elements, which it relates.

    Arranging reads the rendered picture, so where PlantUML cannot draw (*drawable* false) the arranged
    diagram is left out and `laid_out` is empty.
    """
    pair = drawn_pair(repo)
    _related(repo, pair)
    return AwkwardShapes(
        pair=pair,
        sequence=sequence_with_occurrences(repo, pair),
        derived=derived_view(repo, pair),
        laid_out=laid_out(repo, pair) if drawable else "",
        hand_laid=hand_laid(repo, pair),
    )


@dataclass(frozen=True)
class SharedAnalyses:
    """Two analyses of the seeded store that hold one node, bound to an element of the model."""

    first: str
    second: str
    shared_node: str
    element: str


def analyses_sharing_nodes(store: Any, seed: Path, element: str) -> SharedAnalyses:
    """The self-model's assurance seed imported into *store*, and two analyses sharing a bound node."""
    from src.infrastructure.assurance.lifecycle import import_store  # noqa: PLC0415

    import_store(store, seed, replace=True)
    first = str(store.create_analysis("Awkward: first holder", "STPA", tlp="TLP:WHITE"))
    second = str(store.create_analysis("Awkward: second holder", "FMEA", tlp="TLP:WHITE"))
    node = str(store.create_node("control-structure-node", "Awkward: shared controller", analysis_id=first))
    store.add_analysis_member(second, node)
    store.register_arch_ref(node, element, "binds-to")
    return SharedAnalyses(first=first, second=second, shared_node=node, element=element)
