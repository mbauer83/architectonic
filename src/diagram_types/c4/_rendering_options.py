"""The ways a C4 diagram may be drawn differently, declared for its type module and read by its renderer."""

from __future__ import annotations

from collections.abc import Mapping

from src.domain.diagrams.rendering_options import OptionValue, RenderingOption

#: Which way a generated C4 body lays out. Left-to-right is the default because it is what these views were
#: drawn with and what they were read as.
#:
#: It is per diagram because it cannot be global. Bisected against this repository's own `plantuml.jar`:
#: `left to right direction` AND `linetype ortho` AND a nested cluster crashes dot — all three together, on a
#: view of eleven boxes with no hidden edges at all. Any one of the three removed renders it, and the 45-box
#: component view with four nested groups behaves identically. Neither of the other two is available to give
#: up: ortho is the only routing that has looked right here, and the direction is worth keeping wherever it can
#: be. So a diagram that nests boundaries and hits the crash says so for itself, and every other diagram keeps
#: the default.
DIRECTION = "direction"
NODE_DESCRIPTIONS = "node_descriptions"

#: The PlantUML statement each direction is drawn with.
DIRECTION_STATEMENTS: Mapping[str, str] = {
    "left_to_right": "left to right direction",
    "top_to_bottom": "top to bottom direction",
}


def c4_rendering_options(c4_config: Mapping[str, object]) -> tuple[RenderingOption, ...]:
    """The options a C4 type offers; whether a node's description is drawn defaults to what its config says."""
    return (
        RenderingOption(
            name=DIRECTION,
            label="Direction",
            description=(
                "Which way the picture reads. Top to bottom where the view nests boundaries — a grouping, or a "
                "deployment node inside another — and the picture fails: left to right with orthogonal routing "
                "and a nested cluster is a combination GraphViz cannot lay out."
            ),
            values=(OptionValue("left_to_right", "Left to right"), OptionValue("top_to_bottom", "Top to bottom")),
            default="left_to_right",
        ),
        RenderingOption(
            name=NODE_DESCRIPTIONS,
            label="Node descriptions",
            description="Whether an element shows its description under its name.",
            values=(OptionValue("hidden", "Hidden"), OptionValue("shown", "Shown")),
            default="shown" if c4_config.get("show_node_descriptions") is True else "hidden",
        ),
    )
