"""The ways an ArchiMate view may be drawn differently, declared for its type module and read by its renderer."""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.diagrams.rendering_options import OptionValue, RenderingOption

DIRECTION = "direction"
TYPE_MARKERS = "type_markers"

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
    )
