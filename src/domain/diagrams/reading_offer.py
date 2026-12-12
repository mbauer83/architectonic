"""What reading a diagram of one type offers: a reach, and whether its flow can be shown.

Reading a diagram is following it from a selection — what leads to what is selected and what it leads to,
as far as the reader asks (the reach), and the direction of what was crossed shown moving (the flow). What
there is to follow is the type's to say: on a view of the model it is the relations the picture draws; on a
sequence it is which message sets off which; on an activity it is the flow between steps, and a step's lane
is where it is drawn rather than a way through. A type that draws nothing to follow offers no reading.

Declared here, by the type, and served to every surface (`GET /api/diagram-types`, `artifact_help`), so a
reader — the diagram page's Reading panel, or an agent deciding how to read a diagram — asks the type rather
than deciding by the spelling of its name. The panel had offered the same reach and flow on every picture,
and on a sequence or an activity they followed where an item is placed instead of what happens next.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ReadingOffer:
    """What a reader may ask of a diagram of one type."""

    #: What a reach follows there, in a sentence a reader is shown.
    reach: str
    #: Whether the picture can show the flow along what a reach crossed: it draws each of those as a line
    #: with a direction. False where what is followed is not drawn as a line of its own.
    flow: bool
    #: The type's own connection kinds a reach follows, where it follows only some of what the diagram
    #: states; None where it follows every relation the picture draws.
    follows: frozenset[str] | None = None

    def as_served(self) -> dict[str, object]:
        """This offer as every surface answers it."""
        return {
            "reach": self.reach, "flow": self.flow,
            "follows": None if self.follows is None else sorted(self.follows),
        }


#: What a picture of the model offers: every relation it draws is followed, in the relation's direction.
ALONG_DRAWN_RELATIONS = ReadingOffer(
    reach=(
        "Reach follows the relations this diagram draws, each in its direction; a relation without a "
        "direction is followed both ways."
    ),
    flow=True,
)


def served_reading(offer: ReadingOffer | None) -> dict[str, object] | None:
    """What a surface answers for a type's reading: the offer, or null for a type that offers none."""
    return None if offer is None else offer.as_served()
