"""A reply answers an earlier call (UML §17.12.22 `reply`) — advice, because the call may be off the page.

A module rule rather than a facet: which earlier message a reply answers is a question of message
sorts, which only this type knows. Advice and not a warning (owner decision Q8): a sequence diagram
often starts mid-conversation, and the call a reply answers may be drawn on another diagram.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterator
from dataclasses import dataclass, field

from src.domain.diagrams.structure.content import DiagramContent, Node
from src.domain.diagrams.structure.declaration import ModuleRuleViolation
from src.domain.diagrams.structure.facets import Span
from src.domain.diagrams.structure.spans import SpanRange, span_ranges

REPLY_ANSWERS_A_CALL = "A450"

_MESSAGE = "message"
_SENDER = "seq-from"
_RECEIVER = "seq-to"
_CALL = "sync"
#: The combined fragments that run at most one of their operands, or may run none (UML §17.12.15):
#: `alt` chooses one, `opt` and `break` run theirs or not, `loop` runs its zero or more times.
_MAY_NOT_RUN = frozenset({"opt", "break", "loop"})
_BRANCHING = _MAY_NOT_RUN | {"alt"}


def _ends(content: DiagramContent, message: Node) -> tuple[str, str] | None:
    senders = content.links_from(message.id, _SENDER)
    receivers = content.links_from(message.id, _RECEIVER)
    if len(senders) != 1 or len(receivers) != 1:
        return None
    return senders[0].target, receivers[0].target


@dataclass
class _Branching:
    """A combined fragment whose operands do not all run, and the calls open as each is entered and left.

    Every operand starts from the calls open where the fragment starts: operands of an alternative
    exclude one another, so a reply in one answers nothing for the next. After the fragment a call is
    open if any way through it leaves it open — including the way that runs no operand, where the
    fragment has one (`skippable`).
    """

    operands: tuple[SpanRange, ...]
    skippable: bool
    entered_with: Counter[tuple[str, str]] = field(default_factory=Counter)
    left_with: list[Counter[tuple[str, str]]] = field(default_factory=list)

    @property
    def length(self) -> int:
        return self.operands[-1].end - self.operands[0].start

    def before(self, position: int, open_calls: Counter[tuple[str, str]]) -> Counter[tuple[str, str]]:
        """The calls open as the message at *position* is read, where an operand starts there."""
        if position == self.operands[0].start:
            self.entered_with = open_calls.copy()
            self.left_with = [self.entered_with] if self.skippable else []
            return open_calls
        if any(position == operand.start for operand in self.operands[1:]):
            self.left_with.append(open_calls)
            return self.entered_with.copy()
        return open_calls

    def after(self, position: int, open_calls: Counter[tuple[str, str]]) -> Counter[tuple[str, str]]:
        """The calls open once the message at *position* is read, where the fragment ends there."""
        if position != self.operands[-1].end:
            return open_calls
        still_open: Counter[tuple[str, str]] = Counter()
        for way in (*self.left_with, open_calls):
            still_open |= way
        return still_open


def _branchings(content: DiagramContent, fragments: Span | None) -> list[_Branching]:
    """Every readable fragment whose operands are alternatives or may not run, outermost first."""
    if fragments is None:
        return []
    kind_of = {node.id: str(node.fields.get("kind") or "") for node in content.of_kind(fragments.kind)}
    found = [
        _Branching(ranges, skippable=kind_of[owner] in _MAY_NOT_RUN or len(ranges) == 1)
        for owner, ranges in span_ranges(content, fragments).items()
        if not isinstance(ranges, str) and ranges and kind_of[owner] in _BRANCHING
    ]
    return sorted(found, key=lambda branching: -branching.length)


def replies_answering_no_call(
    content: DiagramContent, *, fragments: Span | None = None,
) -> Iterator[ModuleRuleViolation]:
    """Each reply with no earlier, unanswered synchronous call from its receiver to its sender.

    *fragments* is the type's declared span of combined fragments over messages. Earlier is read
    along the way a message is reached, not along the page: within an operand of `alt`, the calls
    open are those open where the fragment starts and those the operand itself makes.
    """
    branchings = _branchings(content, fragments)
    open_calls: Counter[tuple[str, str]] = Counter()
    for position, message in enumerate(content.of_kind(_MESSAGE)):
        for branching in branchings:
            open_calls = branching.before(position, open_calls)
        yield from _unanswered(content, message, open_calls)
        for branching in reversed(branchings):
            open_calls = branching.after(position, open_calls)


def _unanswered(
    content: DiagramContent, message: Node, open_calls: Counter[tuple[str, str]],
) -> Iterator[ModuleRuleViolation]:
    """Count *message* into *open_calls*, and report it where it is a reply that answers none of them."""
    ends = _ends(content, message)
    if ends is None:
        return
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
            return
