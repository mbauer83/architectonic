"""What a portable file of a sequence diagram may carry: the lifelines and the messages the picture draws.

A message is drawn as an arrow from the lifeline that sends it to the one that receives it, and the file states
it as that relation. The reader reads a sequence as the diagram page does (`SEQUENCE_READING`): by what sets off
what, from the messages' placements on their lifelines (`seq-from`, `seq-to`) and from which message closes its
sender's activation (`arrow`, `deactivate_source`); the file carries those as the page reads them. Which
messages are drawn is the renderer's own answer (`message_line`): one whose ends do not suit its sort is kept
only as a comment, which the file's picture does not carry, so neither does its data. Notes, fragments,
references, boxes, dividers and delays are drawn and leave only as the picture shows them.
"""

from __future__ import annotations

from collections.abc import Mapping

from src.diagram_types.sequence._messages import MessageEnds, message_line
from src.domain.diagrams.portable_contents import DrawnArrow, PortableContents, PortableKind

_SENDER, _RECEIVER = "seq-from", "seq-to"


def _draws(kind: str, item: Mapping[str, object], leaving: frozenset[str]) -> bool:
    if kind != "message":
        return True
    message_id = str(item["id"])
    ends = MessageEnds(
        {message_id: _SENDER} if _SENDER in leaving else {},
        {message_id: _RECEIVER} if _RECEIVER in leaving else {},
        {},
    )
    line = message_line(item, ends)
    return line is not None and not line.startswith("'")


SEQUENCE_PORTABLE_CONTENTS = PortableContents(
    elements={
        "lifeline": PortableKind(shown=frozenset({"participant_type"})),
        # The reader finds a message's arrow by the order of the drawn ones and which of them draw one.
        # and the page's reading follows a message's activation by its sort and whether it closes its sender's.
        "message": PortableKind(mapped_by=frozenset({"id", "arrow", "deactivate_source"}), shown=frozenset({"arrow"})),
    },
    relation_types=frozenset({_SENDER, _RECEIVER}),
    arrows=(DrawnArrow(kind="message", sender=_SENDER, receiver=_RECEIVER),),
    draws=_draws,
)
