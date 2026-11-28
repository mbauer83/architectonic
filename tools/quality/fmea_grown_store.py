"""An FMEA analysis the size at which the matrix stopped fitting a transport event.

Fifty nominated elements, three failure modes each (two safety, one security), over an architecture
graph in which the elements stand in for one another and all rely on one shared provider. That is the
shape that makes the drafted occurrence rationale grow: every sibling sharing the provider is a
common-cause line in every element's draft, so one draft is O(siblings) and a grid that copies it per
cell is O(rows × siblings). Fifty rows is the scale the evaluation measured the conformance walk dying
at, with a 1,048,576-byte event limit.

The store is the caller's own, so its counts are the caller's to assert. The response-budget gate grows
its fixture through `grow` too (`tools.quality.fixture_growth`), binding the rows to elements it authored.
"""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.domain.assurance.fmea_structural_signals import TypedEdge

ROWS = 50
GUIDEWORDS = ("no-function", "partial-function", "intermittent-function")
CONSUMER = "APP@1900000000.consum"
PROVIDER = "NOD@1900000001.provid"


def element(index: int) -> str:
    return f"APP@19{index:08d}.elem{index:02d}"


@dataclass(frozen=True)
class GrownAnalysis:
    analysis_id: str
    elements: tuple[str, ...]
    failure_modes: tuple[str, ...]


def grow(store: Any, *, rows: int = ROWS, elements: Sequence[str] = ()) -> GrownAnalysis:
    """Author the analysis into `store`, straight through the store: what is under test is the read.

    Each row binds to one of `elements` — real architecture elements, where the caller has grown an
    architecture the matrix can read — or, without them, to a synthetic id `sibling_basis` describes.
    """
    analysis = str(store.create_analysis("Grown failure modes", "FMEA", tlp="TLP:WHITE"))
    elements = tuple(elements) or tuple(element(index) for index in range(rows))
    failure_modes: list[str] = []
    for index, bound in enumerate(elements):
        controller = str(store.create_node(
            "control-structure-node", f"Controller {index}", analysis_id=analysis,
        ))
        store.register_arch_ref(controller, bound, "binds-to")
        for position, guideword in enumerate(GUIDEWORDS):
            failure = str(store.create_node(
                "failure-mode", f"Element {index}: {guideword}", analysis_id=analysis,
                failure_type=guideword, concern_class="security" if position == 2 else "safety",
            ))
            store.register_arch_ref(failure, bound, "binds-to")
            failure_modes.append(failure)
    return GrownAnalysis(analysis, elements, tuple(failure_modes))


def _serving(source: str, target: str) -> TypedEdge:
    return TypedEdge(
        connection_id=f"{source}--{target}", source_id=source, target_id=target,
        connection_type="archimate-serving", role="dependency", strength=4,
    )


def sibling_basis(rows: int = ROWS) -> ArchitectureBasis:
    """One consumer relying on every element, and every element relying on one provider."""
    elements = [element(index) for index in range(rows)]
    edges = tuple(_serving(CONSUMER, bound) for bound in elements) + tuple(
        _serving(bound, PROVIDER) for bound in elements
    )
    entities = {
        bound: {"name": f"Element {index}", "artifact_type": "application-component"}
        for index, bound in enumerate(elements)
    }
    return ArchitectureBasis(edges=edges, entities=entities, assembled=True)
