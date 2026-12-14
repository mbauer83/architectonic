"""What a reference written by a promotion records of what it replaced, so the promotion can be taken back.

A promotion replaces an engagement artifact with a reference to the enterprise one. Two things about the
artifact are then held nowhere else: where it lay in this repository — its group is part of its path — and
the relations it owned that could not go along, because their other end stayed in the engagement. A reference
is never the source of a directed relation, so each such relation got one of three outcomes, and the
reference keeps the original of every one:

* `rehome` — a relation that says the same of both ends is stored with the engagement entity instead;
* `downgrade` — a directed relation is replaced by an association the engagement entity owns (`stand-in`
  names its type);
* `leave_behind` — nothing live stands for the relation.

Stored under `promoted-from` in the reference's frontmatter (`enterprise_reference.PROMOTED_FROM`). A
reference no promotion wrote, or one written before this was recorded, has none: `promotion_provenance`
answers None and the engagement's history is read instead.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from typing import Literal, get_args

from src.application.modeling.enterprise_reference import PROMOTED_FROM

#: What became of an owned relation whose other end stayed in the engagement.
RelationOutcome = Literal["rehome", "downgrade", "leave_behind"]

#: What a caller may state for a directed relation; `rehome` is never stated, it follows from the type.
RelationChoice = Literal["downgrade", "leave_behind"]

_PATH, _COMMIT, _RELATIONS, _AT = "path", "commit", "relations", "promoted-at"
_OUTCOME, _STAND_IN, _TYPE, _TARGET = "outcome", "stand-in", "type", "target"

#: The fields of a relation as the write path reads one section, by the name the record gives each.
_SECTION_FIELDS: tuple[tuple[str, str], ...] = (
    ("description", "description"),
    ("source-multiplicity", "src_multiplicity"),
    ("target-multiplicity", "tgt_multiplicity"),
    ("associated-entities", "associated_entities"),
    ("specialization", "specialization"),
    ("metadata", "metadata"),
)


def relation_outcome(text: object) -> RelationOutcome | None:
    """The outcome `text` names, or None where it names none."""
    return next((one for one in get_args(RelationOutcome) if one == text), None)


def relation_choice(text: object) -> RelationChoice | None:
    """The choice `text` names, or None where it names none a caller may state."""
    return next((one for one in get_args(RelationChoice) if one == text), None)


@dataclass(frozen=True, slots=True)
class RelationOriginal:
    """One relation the promoted artifact owned, as it was, and what became of it.

    `section` is the relation as the write path reads a section of a relations file (`connection_type`,
    `target_entity` and whatever else it stated), so putting it back is writing that section again."""

    outcome: RelationOutcome
    section: Mapping[str, object]
    stand_in: str = ""

    @property
    def connection_type(self) -> str:
        return str(self.section.get("connection_type", ""))

    @property
    def target(self) -> str:
        return str(self.section.get("target_entity", ""))


@dataclass(frozen=True, slots=True)
class PromotionProvenance:
    """Where a promoted artifact lay in the engagement, on which commit of the engagement it was promoted
    (empty where the engagement is not under git), when (to the millisecond, `YYYY-MM-DDTHH:MM:SS.mmmZ`; empty
    where a reference was written before this was recorded), and the relations that did not go along.

    When matters to a rejection: it can only be of a promotion made before it was decided. A reference written
    later is of a later promotion of the same artifact, which that rejection has nothing to take back of."""

    path: str
    commit: str = ""
    relations: tuple[RelationOriginal, ...] = field(default_factory=tuple)
    promoted_at: str = ""

    def made_before(self, moment: datetime) -> bool:
        """Whether the promotion was made before `moment`; one that does not say when is taken to have been."""
        if not self.promoted_at:
            return True
        try:
            made = datetime.fromisoformat(self.promoted_at.replace("Z", "+00:00"))
        except ValueError:
            return True
        return made < moment


def provenance_frontmatter(provenance: PromotionProvenance) -> dict[str, object]:
    """The frontmatter a reference carries for `provenance`: the one field, by its name."""
    stated: dict[str, object] = {_PATH: provenance.path}
    if provenance.commit:
        stated[_COMMIT] = provenance.commit
    if provenance.promoted_at:
        stated[_AT] = provenance.promoted_at
    if provenance.relations:
        stated[_RELATIONS] = [_relation_row(one) for one in provenance.relations]
    return {PROMOTED_FROM: stated}


def promotion_provenance(fields: Mapping[str, object]) -> PromotionProvenance | None:
    """What a reference's frontmatter records of the promotion that wrote it, or None where it records none."""
    stated = fields.get(PROMOTED_FROM)
    if not isinstance(stated, Mapping) or not isinstance(path := stated.get(_PATH), str) or not path:
        return None
    rows = stated.get(_RELATIONS)
    relations = (_relation(row) for row in rows if isinstance(row, Mapping)) if isinstance(rows, list) else ()
    return PromotionProvenance(
        path=path, commit=str(stated.get(_COMMIT) or ""),
        relations=tuple(one for one in relations if one is not None), promoted_at=str(stated.get(_AT) or ""),
    )


def _relation_row(original: RelationOriginal) -> dict[str, object]:
    row: dict[str, object] = {
        _OUTCOME: original.outcome, _TYPE: original.connection_type, _TARGET: original.target,
    }
    if original.stand_in:
        row[_STAND_IN] = original.stand_in
    for recorded, read in _SECTION_FIELDS:
        value = original.section.get(read)
        if value:
            row[recorded] = _plain(value)
    return row


def _relation(row: Mapping[object, object]) -> RelationOriginal | None:
    outcome = relation_outcome(row.get(_OUTCOME))
    conn_type, target = row.get(_TYPE), row.get(_TARGET)
    if outcome is None or not isinstance(conn_type, str) or not isinstance(target, str):
        return None
    section: dict[str, object] = {"connection_type": conn_type, "target_entity": target}
    section.update({read: row[recorded] for recorded, read in _SECTION_FIELDS if row.get(recorded)})
    return RelationOriginal(outcome=outcome, section=section, stand_in=str(row.get(_STAND_IN) or ""))


def _plain(value: object) -> object:
    """A value as YAML states it: a tuple is written as the list it reads back as."""
    if isinstance(value, Mapping):
        return {str(key): _plain(one) for key, one in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(one) for one in value]
    return value
