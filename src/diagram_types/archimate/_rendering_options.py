"""The ways an ArchiMate view may be drawn differently, declared for its type module and read by its renderer."""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.diagrams.authored_groupings import RuleKind
from src.domain.diagrams.rendering_options import OptionSwitch, OptionValue, RenderingOption

DIRECTION = "direction"
TYPE_MARKERS = "type_markers"
LAYER_BOXES = "layer_boxes"
TYPE_BOXES = "type_boxes"

#: A kind of box the renderer computes from the members.
AUTOMATIC = "automatic"
#: A kind of box the diagram states as its own groupings: none of that kind is computed.
OWN = "own"

#: The PlantUML statement each direction is drawn with.
DIRECTION_STATEMENTS: Mapping[str, str] = {
    "top_to_bottom": "top to bottom direction",
    "left_to_right": "left to right direction",
}

#: PlantUML's own direction, which a picture of boxes has never stated.
DEFAULT_DIRECTION = "top_to_bottom"

#: An element's type is marked by the standard's glyph in its label.
ICONS = "icons"
#: An element shows its name alone, its type told by its fill: the stereotype is hidden in every view.
LABELS = "labels"


def archimate_rendering_options(type_markers_default: str = ICONS) -> tuple[RenderingOption, ...]:
    """The options an ArchiMate view offers. How a type is marked defaults to what the deployment says
    (`diagrams.archimate_type_markers`), which is `icons` unless it says otherwise."""
    return (
        RenderingOption(
            name=DIRECTION,
            label="Direction",
            description="Which way the picture reads: the order PlantUML ranks the elements and their boxes in.",
            values=(OptionValue("top_to_bottom", "Top to bottom"), OptionValue("left_to_right", "Left to right")),
            default=DEFAULT_DIRECTION,
        ),
        RenderingOption(
            name=TYPE_MARKERS,
            label="Type markers",
            description=(
                "Whether an element shows the standard's glyph for its type before its name. Without it the "
                "type is told by the element's fill alone."
            ),
            values=(OptionValue(ICONS, "Glyphs"), OptionValue(LABELS, "Names only")),
            default=type_markers_default if type_markers_default in (ICONS, LABELS) else ICONS,
        ),
        _box_switch(
            LAYER_BOXES, "domain", "Draw layer boxes automatically", "Layer boxes",
            "A box round each layer's elements, computed from what the diagram draws. Off, the diagram's layer "
            "boxes are its own groupings: an element joins one by its rule, and no layer box is added.",
        ),
        _box_switch(
            TYPE_BOXES, "type", "Draw type boxes automatically", "Type boxes",
            "A box round two or more elements of one type, computed from what the diagram draws. Off, the "
            "diagram's type boxes are its own groupings: an element joins one by its rule, and no type box is "
            "added.",
        ),
    )


def _box_switch(name: str, computes: RuleKind, label: str, short_label: str, description: str) -> RenderingOption:
    return RenderingOption(
        name=name,
        label=label,
        description=description,
        values=(OptionValue(AUTOMATIC, "Automatically"), OptionValue(OWN, "The diagram's own")),
        default=AUTOMATIC,
        switch=OptionSwitch(on=AUTOMATIC, off=OWN, short_label=short_label, computes=computes),
    )
