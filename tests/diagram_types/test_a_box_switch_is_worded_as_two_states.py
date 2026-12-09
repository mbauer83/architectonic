"""A box switch is declared as a choice between two states, in words that name the handover (B200, owner 2026-12-09).

"Draw layer boxes automatically" as a checkbox read as shown and hidden, and unchecking it does not hide
anything: it hands the boxes drawn now over to the diagram. Every surface takes its words from the
declaration in the type module, so the declaration is where they are held: the option is named for the kind
of box, its two values read `automatic` and `own`, and its hint and its description say what own means.
"""

from __future__ import annotations

import pytest

from src.diagram_types.archimate._rendering_options import archimate_rendering_options
from src.domain.diagrams.rendering_options import RenderingOption

_SWITCHES = [option for option in archimate_rendering_options() if option.switch is not None]


def test_the_type_declares_box_switches() -> None:
    assert _SWITCHES


@pytest.mark.parametrize("option", _SWITCHES, ids=lambda option: option.name)
def test_a_box_switch_reads_as_two_states_and_names_the_handover(option: RenderingOption) -> None:
    switch = option.switch
    assert switch is not None
    label_of = {value.value: value.label for value in option.values}

    assert (label_of[switch.on], label_of[switch.off]) == ("automatic", "own")
    assert "automatic" not in option.label.lower() and "draw" not in option.label.lower(), option.label
    assert "handed over" in switch.hint and "rename, delete and nest" in switch.hint
    assert "hands" in option.description and "leaves the picture as it is" in option.description
