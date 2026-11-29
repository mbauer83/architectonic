"""A relation's label is read as one text however many lines PlantUML sets it on.

PlantUML sets each word of a relation's text as its own run and says nothing of which runs are the
label and which the texts at the line's ends; the reader tells them apart by where they are set. It
used to decide that run by run, so a three-line label beside a short line, whose first line PlantUML
set nearer the line's start than its middle, was read as two texts: the first line carried with an
end, the rest with the middle, and a takeover drew them ~115 px apart ("One Enterprise Repository,
Many Engagements"). The runs are now gathered into blocks — word after word on a line, line after
line — and a block is an end's text only where every run in it is set nearest that end.

Held over the pair it lives in: what PlantUML draws for a label and an end text, read back through
`read_rendered_picture`, the one reader of the picture's structure.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.domain.diagrams.layout.rendered_picture import RenderedPicture, text_of
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_picture
from src.infrastructure.rendering.puml_runtime import render_puml_svg
from tests.support.rendered_pictures import plantuml_available

_LABEL = (
    "1 -> 1..* | An enterprise repository serves and receives promotions from one or more engagement "
    "repositories."
)


def _picture(puml: str, tmp_path: Path) -> RenderedPicture:
    (tmp_path / "diagram-catalog" / "diagrams").mkdir(parents=True)
    svg, errors = render_puml_svg(puml, tmp_path)
    assert svg is not None, errors
    picture = read_rendered_picture(svg)
    assert isinstance(picture, RenderedPicture), picture.met
    return picture


def _body(relation: str) -> str:
    return (
        "@startuml\nskinparam wrapWidth 240\nskinparam maxMessageSize 240\nskinparam linetype ortho\n"
        'rectangle "Enterprise Repository" as A\nrectangle "Engagement Repository" as B\n'
        f"{relation}\n@enduml\n"
    )


@pytest.mark.skipif(not plantuml_available(), reason="PlantUML is not installed")
def test_a_three_line_label_beside_a_short_line_is_read_back_whole(tmp_path: Path) -> None:
    [relation] = _picture(_body(f"A -- B : {_LABEL}"), tmp_path).relations

    assert text_of(relation.words) == _LABEL
    assert [text_of(words) for words in relation.end_words] == ["", ""]


@pytest.mark.skipif(not plantuml_available(), reason="PlantUML is not installed")
def test_an_end_text_beside_a_long_label_stays_at_its_end(tmp_path: Path) -> None:
    label = _LABEL.split(" | ")[1]
    [relation] = _picture(_body(f'A -- "one or more" B : {label}'), tmp_path).relations

    assert text_of(relation.words) == label
    assert text_of(relation.end_words[relation.ends.index("B")]) == "one or more"
