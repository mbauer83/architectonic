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
            description=(
                "The direction relations run in and the elements of a box follow one another in. Boxes that "
                "no relation connects are set across it: top to bottom sets the elements of a box one below "
                "the other and the layer boxes side by side; left to right sets the elements in a row and the "
                "layer boxes one below the other."
            ),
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
            LAYER_BOXES, "domain", "Layer boxes",
            "Automatic layer boxes are computed: one round each layer's elements. Own layer boxes are the "
            "diagram's groupings: choosing own hands the layer boxes drawn now over to the diagram and leaves the "
            "picture as it is. From then on an element joins the box of its layer, and no layer box is added.",
            "Own layer boxes are the ones drawn now, handed over to the diagram: you can rename, delete and "
            "nest them.",
        ),
        _box_switch(
            TYPE_BOXES, "type", "Type boxes",
            "Automatic type boxes are computed: one round two or more elements of one type. Own type boxes are "
            "the diagram's groupings: choosing own hands the type boxes drawn now over to the diagram and leaves "
            "the picture as it is. From then on an element joins the box of its type, and no type box is added.",
            "Own type boxes are the ones drawn now, handed over to the diagram: you can rename, delete and "
            "nest them.",
            # A new diagram draws no type box until its author asks for them (owner, 2026-12-12); one drawn
            # with them before states so (`d22-archimate-type-boxes-stated`).
            default=OWN,
        ),
    )


def _box_switch(
    name: str, computes: RuleKind, label: str, description: str, hint: str, default: str = AUTOMATIC,
) -> RenderingOption:
    """A kind of box as a choice between two states, worded as states: `automatic` or `own`. The words every
    surface shows for the choice are these — its name, the two states, what own means."""
    return RenderingOption(
        name=name,
        label=label,
        description=description,
        values=(OptionValue(AUTOMATIC, "automatic"), OptionValue(OWN, "own")),
        default=default,
        switch=OptionSwitch(on=AUTOMATIC, off=OWN, hint=hint, computes=computes),
    )
