"""What reading an activity diagram offers: a reach along the flow from a step.

The ways through an activity are the flows its picture draws as arrows — control flow, each arm of a
decision, switch and fork, object flow and a region's interrupt: the same connection kinds a portable file
of the diagram carries as relations (`ACTIVITY_PORTABLE_CONTENTS`). A step's lane, and a partition's or
region's membership, say where a step is drawn; followed as relations they made a reach from a step arrive
at its lane and go on from there to every other step in it.

No flow: PlantUML draws a flow of an activity as loose strokes that several flows share past a merge, with no
line of its own per flow for a direction to be shown moving along. The arrowheads carry the direction.
"""

from __future__ import annotations

from src.diagram_types.activity._portable import ACTIVITY_PORTABLE_CONTENTS
from src.domain.diagrams.reading_offer import ReadingOffer

ACTIVITY_READING = ReadingOffer(
    reach=(
        "Reach follows the flow from a step: control flow, the arms of a decision, switch and fork, object "
        "flow and a region's interrupt. A step's lane is where it is drawn and is not followed."
    ),
    flow=False,
    follows=ACTIVITY_PORTABLE_CONTENTS.relation_types,
)
