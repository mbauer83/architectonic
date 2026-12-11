"""An ArchiMate view's `direction` says what each value does to the elements and to the layer boxes.

`top_to_bottom` names the way relations run and the elements of a box follow one another; the layer boxes
are set across it, side by side. Described only as "which way the picture reads", the default drew a
layered view as a row of layers, and `left_to_right` stacked them: the names read inverted against the
picture, and nothing a caller could read said why.
"""

from __future__ import annotations

from src.diagram_types.archimate._rendering_options import DIRECTION, archimate_rendering_options


def test_the_description_says_where_each_value_sets_the_elements_and_the_layer_boxes() -> None:
    (direction,) = [option for option in archimate_rendering_options() if option.name == DIRECTION]

    said = direction.description
    assert "top to bottom sets the elements of a box one below the other and the layer boxes side by side" in said
    assert "left to right sets the elements in a row and the layer boxes one below the other" in said
