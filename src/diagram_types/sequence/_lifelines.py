"""The lifelines of a sequence diagram: the alias each is declared under, the name each is headed by, and
the declarations themselves, with the boxes drawn around neighbouring ones."""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path
from typing import Any

from src.domain.diagrams.element_correspondence import entity_stated_on
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.infrastructure.rendering.puml_text_escaping import puml_line_text

_PARTICIPANT_KEYWORD: dict[str, str] = {
    "participant": "participant",
    "actor": "actor",
    "boundary": "boundary",
    "control": "control",
    "entity": "entity",
    "database": "database",
    "queue": "queue",
}

#: The figure PlantUML draws at the head of each participant's lifeline, in the words a legend shows: no
#: character draws them, as none draws a corner shape.
PARTICIPANT_FIGURES: dict[str, str] = {
    "participant": "box",
    "actor": "stick figure",
    "boundary": "circle on a bar",
    "control": "circle with an arrowhead",
    "entity": "circle on a line",
    "database": "cylinder",
    "queue": "lying cylinder",
}


def build_alias_map(lifelines: list[dict[str, Any]], repo_root: Path) -> dict[str, str]:
    """Alias every lifeline by a normalized, stable identity — never a positional ``LL{n}``.

    A lifeline is aliased by its own local id, the ``display_alias`` the diagram-local entity extraction
    gives it (``_diagram_entity_extraction.extract_diagram_entities``): the viewer resolves clicks and
    highlights against the diagram context's entity list, where a positional alias has no counterpart.

    One stating the ``entity_id`` shorthand itself takes its element's alias instead. That is not the
    reading of what a lifeline is bound to (`entity_stated_on`), and is kept apart from it on purpose: a
    stored lifeline carries its binding in the ``bindings`` block and gets it back as ``backing_entity_id``,
    so a stored diagram drawn again declares its lifelines under their own ids, and its layout and its
    viewer address them so. Aliasing those by their elements would rename the participants of diagrams
    already written.
    """
    from src.infrastructure.artifact_index import shared_artifact_index_as_read  # noqa: PLC0415

    query = None
    alias_map: dict[str, str] = {}
    for ll in lifelines:
        ll_id = ll.get("id")
        if not ll_id:
            continue
        alias = normalize_puml_alias(str(ll_id))
        entity_id = ll.get("entity_id")
        if entity_id:
            if query is None:
                # As whoever the drawing is for: an element they may not read lends its alias to nothing.
                query = shared_artifact_index_as_read([repo_root])
            entity = query.get_entity(str(entity_id))
            if entity is not None and entity.display_alias:
                alias = normalize_puml_alias(entity.display_alias)
        alias_map[ll_id] = alias
    return alias_map


def participant_lines(
    lifelines: list[dict[str, Any]], boxes: list[dict[str, Any]], alias_map: Mapping[str, str],
    names: Mapping[str, str],
) -> list[str]:
    """Each lifeline's declaration, left to right, with every box drawn around the neighbouring ones it frames.

    A box names its leftmost and rightmost lifeline; one whose ends are missing, reversed, or overlap a box already
    drawn is left out (the declaration refuses all three: span ``nesting: disjoint``), never drawn half.
    """
    order = {str(ll.get("id") or ""): i for i, ll in enumerate(lifelines)}
    opens: dict[int, tuple[dict[str, Any], int]] = {}
    taken: set[int] = set()
    for box in boxes:
        first = order.get(str(box.get("first_lifeline_id") or ""))
        last = order.get(str(box.get("last_lifeline_id") or ""))
        if first is None or last is None or first > last or taken & set(range(first, last + 1)):
            continue
        taken |= set(range(first, last + 1))
        opens[first] = (box, last)
    lines: list[str] = []
    closes_after: int | None = None
    for index, ll in enumerate(lifelines):
        if index in opens:
            box, closes_after = opens[index]
            label = str(box.get("label") or "")
            lines.append(f'box "{puml_line_text(label)}"' if label else "box")
        lines.append(_participant_line(ll, alias_map, names))
        if index == closes_after:
            lines.append("end box")
            closes_after = None
    return lines


def participant_keyword(ll: Mapping[str, object]) -> str:
    """The participant a lifeline is drawn as: its stated type where PlantUML has one, else a plain participant."""
    return _PARTICIPANT_KEYWORD.get(str(ll.get("participant_type") or "participant"), "participant")


def bound_names(lifelines: list[dict[str, Any]], repo_root: Path) -> dict[str, str]:
    """The name of the model element each bound lifeline is a drawing of, by lifeline id.

    The binding is read where the persist path leaves it for a renderer (`backing_entity_id`, restored from
    the `represents` binding) as well as where a write in flight states it (`entity_id`): read only as the
    second, a stored lifeline bound to an element and given no label was headed by its own id.
    """
    from src.infrastructure.artifact_index import shared_artifact_index_as_read  # noqa: PLC0415

    bound = {str(ll["id"]): entity for ll in lifelines if (entity := entity_stated_on(ll))}
    if not bound:
        return {}
    # Read as whoever the drawing is for: a lifeline bound to an element they may not read is headed as one
    # bound to an element that does not exist, by its own id, and not by the hidden element's name.
    query = shared_artifact_index_as_read([repo_root])
    found = {ll_id: query.get_entity(entity_id) for ll_id, entity_id in bound.items()}
    return {ll_id: entity.name for ll_id, entity in found.items() if entity is not None and entity.name}


def _participant_line(ll: dict[str, Any], alias_map: Mapping[str, str], names: Mapping[str, str]) -> str:
    """A lifeline headed by its label; without one by the name of the element it is bound to, else by its id."""
    ll_id = str(ll.get("id") or "")
    label = str(ll.get("label") or names.get(ll_id) or ll_id)
    keyword = participant_keyword(ll)
    return f'{keyword} "{puml_line_text(label)}" as {alias_map.get(ll_id, ll_id)}'
