"""One message as a PlantUML arrow line — every sort the sequence ontology declares.

A message runs between the lifelines its ``seq-from`` and ``seq-to`` connections name. Three sorts have fewer
ends, and PlantUML draws each with its own syntax:

- ``lost`` — a sender and no receiver: the arrow ends in a filled circle at the picture's right edge (``->o]``);
- ``found`` — a receiver and no sender: the arrow starts from a filled circle at the left edge (``[o->``);
- ``return`` — neither end: it answers the call that opened the activation it closes (``return``), so PlantUML
  draws it back to that caller and ends the activation.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from src.infrastructure.rendering.puml_text_escaping import puml_line_text

_ARROW_MAP: Mapping[str, str] = {
    "sync": "->",
    "async": "->>",
    "reply": "-->",
    "self": "->",
    "create": "->",
    "destroy": "-\\\\",
    "lost": "->o",
    "found": "o->",
    "": "->",
}

#: How each sort of message looks once drawn, in characters a legend cell can hold: the line, its head, and
#: what it starts or ends on. Beside the arrow each is spelled with, so the two are read together.
MESSAGE_GLYPHS: Mapping[str, str] = {
    "sync": "───▶",
    "async": "───→",
    "reply": "╌╌╌▶",
    "self": "───▶↩",
    "create": "───▶□",
    "destroy": "───▶✕",
    "lost": "───▶●",
    "found": "●───▶",
    "return": "╌╌╌▶",
}

#: The sort a message is when it states none.
DEFAULT_SORT = "sync"


#: What a message's activation flags append to its arrow. PlantUML applies `--` to the *sender* — it
#: closes the activation the sender is in, typically by replying — and `++` to the receiver, and
#: `--++` does both on one message. So the closing flag is named for the sender (`deactivate_source`).
_ACTIVATION_SUFFIX: Mapping[tuple[bool, bool], str] = {
    (False, False): "",
    (True, False): " ++",
    (False, True): " --",
    (True, True): " --++",
}


class MessageEnds:
    """Which lifeline each message runs from and to, by alias as the picture names them."""

    def __init__(self, from_map: Mapping[str, str], to_map: Mapping[str, str], aliases: Mapping[str, str]) -> None:
        self._from = from_map
        self._to = to_map
        self._aliases = aliases

    def sender(self, message_id: str) -> str:
        lifeline = self._from.get(message_id, "")
        return self._aliases.get(lifeline, lifeline)

    def receiver(self, message_id: str) -> str:
        lifeline = self._to.get(message_id, "")
        return self._aliases.get(lifeline, lifeline)


def message_line(msg: Mapping[str, Any], ends: MessageEnds) -> str | None:
    """The arrow line for *msg*, or a comment keeping its label where its ends are missing; ``None`` to draw nothing."""
    msg_id = str(msg.get("id") or "")
    sort = str(msg.get("arrow") or DEFAULT_SORT)
    src, tgt = ends.sender(msg_id), ends.receiver(msg_id)
    label = puml_line_text(str(msg.get("label") or ""))
    said = f": {label}" if label else ""
    if sort == "return":
        return f"return {label}".rstrip()
    arrow = _ARROW_MAP.get(sort, "->")
    activation = _ACTIVATION_SUFFIX[
        bool(msg.get("activate_target")) and sort != "lost",
        bool(msg.get("deactivate_source")) and sort != "found",
    ]
    if sort == "lost":
        return f"{src} {arrow}]{activation}{said}" if src else _kept(label)
    if sort == "found":
        return f"[{arrow} {tgt}{activation}{said}" if tgt else _kept(label)
    if sort == "self" or (src and src == tgt):
        return f"{src} {arrow} {src}: {label}" if src else None
    if not (src and tgt):
        return _kept(label)
    if sort == "create":
        return f"{src} {arrow} {tgt} **: {label}"
    if sort == "destroy":
        return f"{src} {arrow} {tgt} !!: {label}"
    return f"{src} {arrow} {tgt}{activation}: {label}"


def _kept(label: str) -> str | None:
    return f"' {label}" if label else None
