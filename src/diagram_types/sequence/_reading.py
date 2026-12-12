"""What reading a sequence diagram offers: a reach along what happens, in the order it happens.

A sequence draws no relation between two elements for a reach to follow as a view of the model does: a
message is an element of its own, placed on the lifelines it runs between. Followed that way a lifeline
"reaches" every message that touches it, sent or received, early or late, and a message reaches only its two
lifelines. What a reader follows on a sequence is what sets off what: from a lifeline the messages it sends
and the ones it receives, and from a message the messages its receiver sends while that message keeps it
active — until it replies or its activation is closed — and, the other way, the message that led to it.

No flow: a message is drawn as an arrow already, in the order it is sent, and what a reach crosses from one
message to the next is not a line of the picture.
"""

from __future__ import annotations

from src.domain.diagrams.reading_offer import ReadingOffer

SEQUENCE_READING = ReadingOffer(
    reach=(
        "From a lifeline, reach follows the messages it sends (outgoing) and receives (incoming). From a "
        "message it follows the messages its receiver sends while that message keeps it active, and, "
        "incoming, the message that led to it. A return without stated ends is not followed."
    ),
    flow=False,
)
