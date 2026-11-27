"""A reply answers an earlier call (UML §17.12.22 `reply`) — advice, because the call may be off the page.

A module rule rather than a facet: which earlier message a reply answers is a question of message
sorts, which only this type knows. Advice and not a warning (owner decision Q8): a sequence diagram
often starts mid-conversation, and the call a reply answers may be drawn on another diagram.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.declaration import ModuleRuleViolation

REPLY_ANSWERS_A_CALL = "A450"

_MESSAGE = "message"
_SENDER = "seq-from"
_RECEIVER = "seq-to"
_CALL = "sync"


def _ends(content: DiagramContent, message: Node) -> tuple[str, str] | None:
    senders = content.links_from(message.id, _SENDER)
    receivers = content.links_from(message.id, _RECEIVER)
    if len(senders) != 1 or len(receivers) != 1:
        return None
    return senders[0].target, receivers[0].target


def replies_answering_no_call(content: DiagramContent) -> Iterator[ModuleRuleViolation]:
    """Each reply with no earlier, unanswered synchronous call from its receiver to its sender."""
    open_calls: Counter[tuple[str, str]] = Counter()
    for message in content.of_kind(_MESSAGE):
        ends = _ends(content, message)
        if ends is None:
            continue
        match message.fields.get("arrow") or _CALL:
            case "sync":
                open_calls[ends] += 1
            case "reply":
                answered = (ends[1], ends[0])
                if open_calls[answered] > 0:
                    open_calls[answered] -= 1
                else:
                    yield (message.id,), (
                        f"reply '{message.id}' from '{ends[0]}' answers no earlier call from '{ends[1]}'"
                    )
            case _:
                continue
