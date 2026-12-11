"""Which further drawings an ArchiMate diagram's occurrence statements add, and the alias each is drawn under.

The one reading of an ``occurrence`` statement (``{id, backing_entity_id}``): the renderer draws what it
returns, and the verifier resolves the aliases it assigns — a second drawing of a model element is
``{base alias}__{n}``. It sat in the rendering layer, where the verifier could not reach it, so the
completeness rules did not know an occurrence alias and reported it as resolving to nothing (B112).

What a diagram states of an element's drawings — the further drawings, and the label and the icon of each
instance — leaves with the element when a write takes it off the diagram
(`statements_without_the_drawings_of`), said here because it is this reading that knows which drawings are
an element's.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import replace

from src.application.icons.effective_icons import DISPLAY_ICONS_KEY
from src.domain.artifact_id import canonical_entity_key
from src.domain.diagrams.puml_alias import normalize_puml_alias
from src.domain.ontology_representation.artifact_types import EntityRecord

#: The ``diagram-entities`` key holding per-instance labels: ``{instance id: label}``.
DISPLAY_LABELS_KEY = "display_labels"

#: The statements keyed by instance: an entity's id for its base drawing, an occurrence's id for a further
#: one. The other keys are keyed by what they are (a diagram's own ``icons``, ``type_icons``).
_STATED_BY_INSTANCE = (DISPLAY_LABELS_KEY, DISPLAY_ICONS_KEY)


def occurrence_statements(diagram_entities: Mapping[str, object] | None) -> list[tuple[str, str]]:
    """Every occurrence statement as ``(occurrence id, backing entity id)``, in the order stated.

    The one reading of what makes an item an occurrence: it names both an ``id`` and a
    ``backing_entity_id``. The backing entity is answered by its stable id, whichever spelling the
    statement used, so a short id draws the element as the slugged one does. Whoever needs the further
    drawings of a diagram — to render them, to resolve their aliases, to know which instance ids a
    layout may name — starts here.
    """
    return [
        (occurrence_id, canonical_entity_key(backing_id))
        for items in (diagram_entities or {}).values() if isinstance(items, list)
        for item in items if isinstance(item, dict)
        if (backing_id := str(item.get("backing_entity_id") or "").strip())
        and (occurrence_id := str(item.get("id") or "").strip())
    ]


def occurrence_entities(
    diagram_entities: Mapping[str, object] | None,
    entity_by_id: Mapping[str, EntityRecord],
) -> list[EntityRecord]:
    """Return additional rendered occurrences declared in diagram-entities."""
    counts: dict[str, int] = {}
    result: list[EntityRecord] = []
    by_stable_id = {canonical_entity_key(entity_id): entity for entity_id, entity in entity_by_id.items()}
    for occurrence_id, backing_id in occurrence_statements(diagram_entities):
        backing = by_stable_id.get(backing_id)
        if backing is None or not backing.display_alias:
            continue
        base_alias = normalize_puml_alias(backing.display_alias)
        if not base_alias:
            continue
        counts[backing_id] = counts.get(backing_id, 1) + 1
        result.append(
            replace(
                backing,
                display_alias=occurrence_alias(base_alias, counts[backing_id]),
                host_diagram_id=occurrence_id,
            )
        )
    return result


def occurrence_alias(base_alias: str, drawing: int) -> str:
    """The alias of the *drawing*-th drawing of an element whose first is *base_alias*; counted from 2."""
    return f"{base_alias}__{drawing}"


def backing_entity_ids(diagram_entities: Mapping[str, object] | None) -> list[str]:
    """The model elements this diagram's occurrence statements draw again, read as `occurrence_entities` reads them."""
    return [backing_id for _occurrence, backing_id in occurrence_statements(diagram_entities)]


def statements_without_the_drawings_of(
    diagram_entities: Mapping[str, object], removed_entity_ids: Sequence[str],
) -> tuple[dict[str, object], list[str]]:
    """*diagram_entities* without what it states of the drawings of *removed_entity_ids*, and the occurrence
    ids that went with them.

    A further drawing of a removed element goes, and — for that drawing as for the element's base one — the
    label and the icon stated for the instance. Read where the occurrence statement is read, so what counts as
    a drawing of an element is said once; each item must carry its ``backing_entity_id`` (the stored form keeps
    it in a binding, which `restore_diagram_shorthand` puts back). A key left stating nothing is left out; one
    that stated nothing before is kept as it was.
    """
    gone = {canonical_entity_key(entity) for entity in removed_entity_ids}
    went = [occurrence for occurrence, backing in occurrence_statements(diagram_entities) if backing in gone]
    instances = gone | set(went)

    def still_stated(key: str, value: object) -> object:
        if isinstance(value, list):
            return [
                item for item in value
                if not (isinstance(item, dict) and item.get("backing_entity_id") and str(item.get("id")) in went)
            ]
        if key in _STATED_BY_INSTANCE and isinstance(value, Mapping):
            return {
                instance: stated for instance, stated in value.items()
                if canonical_entity_key(str(instance)) not in instances
            }
        return value

    kept = {key: still_stated(key, value) for key, value in diagram_entities.items()}
    return {key: value for key, value in kept.items() if value or not diagram_entities[key]}, went


def _mapping(value: object) -> Mapping[object, object]:
    return value if isinstance(value, Mapping) else {}


def stated_of_entities_not_held(
    diagram_entities: Mapping[str, object], held_entity_ids: Sequence[str],
) -> dict[str, list[str]]:
    """What *diagram_entities* states of drawings of entities that are not among *held_entity_ids*: the
    instance ids, by the key that states them; empty where every drawing stated is of an entity held.

    The other side of `statements_without_the_drawings_of`, by the same reading: an instance is an entity's
    base drawing or a further drawing that names its element, and what is stated of one whose entity the
    diagram does not hold is what a removal would have taken. Each item must carry its ``backing_entity_id``.
    """
    held = {canonical_entity_key(entity) for entity in held_entity_ids}
    further = dict(occurrence_statements(diagram_entities))
    not_held = {backing for backing in further.values() if backing not in held} | {
        canonical_entity_key(str(instance))
        for key in _STATED_BY_INSTANCE
        if isinstance(stated := diagram_entities.get(key), Mapping)
        for instance in stated
        if instance not in further and canonical_entity_key(str(instance)) not in held
    }
    if not not_held:
        return {}
    kept, went = statements_without_the_drawings_of(diagram_entities, sorted(not_held))
    left = {
        key: [str(instance) for instance in stated if instance not in _mapping(kept.get(key))]
        for key in _STATED_BY_INSTANCE if isinstance(stated := diagram_entities.get(key), Mapping)
    }
    return {key: instances for key, instances in {"occurrence": went, **left}.items() if instances}
