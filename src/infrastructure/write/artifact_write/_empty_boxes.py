"""A saved diagram holds no empty box: what every write that states groupings does with one (owner, B200).

An editing session may keep a box that holds nothing, drawn and marked, so its author can put things into it.
The diagram that is written never holds one: a box nothing settles in — new and never filled, or emptied — is
left out of the write, with the layout that sized it, and the write says which in its warnings. The same rule
holds for groupings stated over REST or MCP. A file can still hold one from before, or from a hand edit; the
verifier names it (W388).
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.application.verification._verifier_rules_own_boxes import boxes_holding_nothing
from src.application.verification.artifact_verifier import ArtifactVerifier
from src.domain.diagrams.authored_groupings import GROUPING_ID_KEY
from src.domain.diagrams.layout.layout_block import layout_as_written, read_layout
from src.domain.diagrams.own_boxes import without_groupings


def drawn_as(entity_ids_used: object, diagram_entities: object, bindings: object) -> dict[str, object]:
    """What a written diagram states about what it draws, as a frontmatter says it."""
    return {"entity-ids-used": entity_ids_used, "diagram-entities": diagram_entities, "bindings": bindings}


def without_empty_boxes(
    groupings: list[dict[str, object]], drawn: Mapping[str, object], *, verifier: ArtifactVerifier,
    layout: dict[str, object] | None, warnings: list[str],
) -> tuple[list[dict[str, object]], dict[str, object] | None]:
    """*groupings* and *layout* with every box *drawn* would leave empty taken out; each named in *warnings*.

    *drawn* is what the written diagram states about what it draws: `entity-ids-used`, `diagram-entities`,
    `bindings`.
    """
    types = verifier.runtime_catalogs.ontology.all_entity_types()

    def domain_of_type(artifact_type: str) -> str:
        info = types.get(artifact_type)
        return info.hierarchy[0] if info is not None and info.hierarchy else "common"

    registry = verifier.registry
    if registry is None or not groupings:
        return groupings, layout
    empty = boxes_holding_nothing({**drawn, "authored-groupings": groupings}, registry, domain_of_type=domain_of_type)
    if not empty:
        return groupings, layout
    labels = ", ".join(f"“{one.get('label', '')}”" for one in empty)
    warnings.append(f"Left out of the saved diagram, because nothing is in them: the empty boxes {labels}.")
    return without_groupings(groupings, empty), _without_boxes(layout, [one.get(GROUPING_ID_KEY) for one in empty])


def _without_boxes(layout: dict[str, object] | None, ids: Sequence[object]) -> dict[str, object] | None:
    if layout is None:
        return None
    stated = read_layout(layout)
    gone = frozenset(key for key in stated.boxes if key in ids)
    return layout_as_written(stated.without(boxes=gone)) if gone else layout
