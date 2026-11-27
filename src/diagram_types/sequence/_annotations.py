"""What a sequence diagram draws *between* messages: notes, references, dividers and delays.

Each is anchored by ``after_message_id`` — drawn right after that message, or at the end where it names none or a
message the diagram does not hold (the ontology's ``reanchor-previous`` keeps a stored anchor valid). After one
message they are drawn in a fixed order — notes, then references, then delays, then dividers — so a note stays with
the message it comments on and a divider opens what follows.

- ``note`` — ``note left of A`` / ``note right of A`` / ``note over A, B``;
- ``interaction_use`` — ``ref over A, B : label``, an interaction drawn elsewhere (UML §17.7);
- ``delay`` — ``...label...``, time passing (UML §17.8 duration, PlantUML's delay);
- ``divider`` — ``== label ==``, a titled line across the diagram.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from src.infrastructure.rendering.puml_text_escaping import puml_line_text
from src.infrastructure.rendering.sentinel_links import sentinel_link

Record = Mapping[str, Any]
Aliases = Mapping[str, str]


def _lifeline_aliases(record: Record, aliases: Aliases) -> list[str]:
    ids = record.get("lifeline_ids")
    return [aliases.get(str(one), str(one)) for one in ids if one] if isinstance(ids, list) else []


def _note(note: Record, aliases: Aliases) -> str | None:
    text = str(note.get("text") or "")
    over = _lifeline_aliases(note, aliases)
    if not (text and over):
        return None
    placement = str(note.get("placement") or "right_of")
    said = puml_line_text(text)
    if placement == "over":
        return f"note over {', '.join(over)}: {said}"
    side = "left" if placement == "left_of" else "right"
    return f"note {side} of {over[0]}: {said}"


def _reference(reference: Record, aliases: Aliases) -> str | None:
    """A reference over its lifelines; where it points at a stored diagram, its name is a link to it (OD-ref)."""
    over = _lifeline_aliases(reference, aliases)
    label = puml_line_text(str(reference.get("label") or ""))
    refers_to = str(reference.get("refers_to") or "")
    named = sentinel_link(refers_to, label) if refers_to else label
    return f"ref over {', '.join(over)} : {named}" if over and label else None


def _delay(delay: Record, aliases: Aliases) -> str:
    del aliases
    label = puml_line_text(str(delay.get("label") or ""))
    return f"...{label}..." if label else "..."


def _divider(divider: Record, aliases: Aliases) -> str:
    del aliases
    label = puml_line_text(str(divider.get("label") or ""))
    return f"== {label} ==" if label else "== =="


#: Each anchored kind, in the order it is drawn after one message, with its line.
_DRAWN: Sequence[tuple[str, Callable[[Record, Aliases], str | None]]] = (
    ("note", _note),
    ("interaction_use", _reference),
    ("delay", _delay),
    ("divider", _divider),
)

ANCHORED_KINDS: tuple[str, ...] = tuple(kind for kind, _ in _DRAWN)


class Annotations:
    """The anchored records of a diagram, grouped by the message each follows."""

    def __init__(
        self, records: Mapping[str, Sequence[Record]], message_ids: frozenset[str], aliases: Aliases,
    ) -> None:
        self._aliases = aliases
        self._after: dict[str, list[str]] = {}
        self._at_end: list[str] = []
        for kind, draw in _DRAWN:
            for record in records.get(kind, ()):
                line = draw(record, aliases)
                if line is None:
                    continue
                anchor = str(record.get("after_message_id") or "")
                (self._after.setdefault(anchor, []) if anchor in message_ids else self._at_end).append(line)

    def after(self, message_id: str) -> list[str]:
        return self._after.get(message_id, [])

    def at_end(self) -> list[str]:
        return self._at_end
