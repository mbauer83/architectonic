"""What a portable file of an activity diagram may carry: its lanes and steps, and the flows between steps.

The flows are the relations the reach walks: control flow, each arm of a decision, switch and fork, object
flow and a region's interrupt. A step's lane and a partition's or region's membership are where a step is
drawn, not a way through the activity, and a note is drawn only where it is attached: neither leaves as
data.
"""

from __future__ import annotations

from src.domain.diagrams.portable_contents import PortableContents, PortableKind

_STEP = PortableKind()

ACTIVITY_PORTABLE_CONTENTS = PortableContents(
    elements={
        "swimlane": _STEP,
        "action": _STEP,
        "decision": PortableKind(shown=frozenset({"condition"})),
        "switch": PortableKind(shown=frozenset({"expression"})),
        "fork": _STEP,
        "end": PortableKind(shown=frozenset({"end_kind"})),
        "object_node": PortableKind(shown=frozenset({"state"})),
        "partition": _STEP,
        "interruptible_region": _STEP,
    },
    relation_types=frozenset({
        "step-flow", "step-then", "step-else", "step-elseif", "step-case", "step-fork-branch",
        "object-flow", "region-interrupt",
    }),
)
