"""PlantUML's picture with each relation drawn in the notation its type declares: line ends and dash style only.

PlantUML cannot draw all of a modelling language's relationship notation. It draws serving and triggering
with one arrowhead, flow and influence with one, and assignment without its ball. The relation each line
draws is known — the diagram states it, and `relation_identities` joins it to the line — and so is the
notation its type declares (`relation_notation`). Where the line does not read back as that notation
(`drawn_notation`), its decorations are replaced by the declared ones (`notation_drawing`), placed where
PlantUML's sat (`relation_decorations`), and its dash style is set to the declared one.

**What it may change, and what it may not.** The decorations at a line's two ends, how far the line runs
into them, and its dash pattern. Never a route, a position, a box or a label: a line keeps every point
PlantUML gave it but its two end points, which move along its own last runs to meet a decoration of
another length. A relation already drawn in its notation is not touched, and a picture none of whose
relations needed correcting is handed back byte for byte.

**Fail-closed**, as the composer is. A picture whose structure is not one this project reads is drawn as
PlantUML drew it, with a warning saying why: wrong arrowheads on a true picture are better than no picture.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from xml.etree.ElementTree import Element

from src.domain.diagrams.layout.drawn_notation import NotatedRelation, notation_drawn
from src.domain.diagrams.layout.geometry import Point
from src.domain.diagrams.layout.rendered_picture import DrawnRelation, NotReadable, RenderedPicture
from src.domain.ontology_representation.relation_notation import EndMarker, RelationNotation
from src.infrastructure.rendering.layout._svg_drawing import Unreadable, path_course, style_of
from src.infrastructure.rendering.layout._svg_relations import RelationMarkup
from src.infrastructure.rendering.layout.notation_drawing import DASHES, DRAWN_AT, Stroke, decoration
from src.infrastructure.rendering.layout.plantuml_svg_reader import read_rendered_drawing
from src.infrastructure.rendering.layout.relation_decorations import EndFrame, frame_as_drawn, placed_decorations
from src.infrastructure.rendering.layout.relation_identities import relation_keys_by_index
from src.infrastructure.rendering.layout.svg_markup import written_svg
from src.infrastructure.rendering.layout.svg_path_data import UnreadablePath, with_ends_at


def _warning(met: str) -> str:
    return f"Relation notation drawn as PlantUML drew it: its picture could not be read ({met})"


def _end_frames(drawn: DrawnRelation, picture: RenderedPicture) -> tuple[EndFrame, EndFrame]:
    """Where each end's decoration sits on the picture as drawn, first end then second."""
    first, second = (picture.extent_of(alias) for alias in drawn.ends)
    if first is None or second is None:
        raise Unreadable(f"a relation between {drawn.ends[0]!r} and {drawn.ends[1]!r}, one of which is not drawn")
    return (
        frame_as_drawn(drawn.first_marks, drawn.course[::-1], first),
        frame_as_drawn(drawn.second_marks, drawn.course, second),
    )


def _line_end(frame: EndFrame, gap: float) -> Point:
    return Point(frame.at.x - frame.heading[0] * gap, frame.at.y - frame.heading[1] * gap)


def _with_dashes(line: Element, notation: RelationNotation) -> str:
    style = {name: value for name, value in style_of(line).items() if name != "stroke-dasharray"}
    if (dashes := DASHES[notation.line]) is not None:
        style["stroke-dasharray"] = dashes
    return "".join(f"{name}:{value};" for name, value in style.items())


def _redrawn(markup: RelationMarkup, drawn: DrawnRelation, markers: Sequence[EndMarker], frames: Sequence[EndFrame],
             notation: RelationNotation) -> None:
    """*markup*'s group drawn with *markers* at its first and second ends, in place."""
    stroke = Stroke.of(markup.line)
    decorations = [decoration(marker, stroke) for marker in markers]
    for old in (*markup.first_marks, *markup.second_marks):
        markup.group.remove(old)
    for drawn_decoration, frame in zip(decorations, frames, strict=True):
        markup.group.extend(placed_decorations(drawn_decoration.drawing, DRAWN_AT, frame))
    first_end, second_end = (_line_end(frame, made.gap) for frame, made in zip(frames, decorations, strict=True))
    as_written = path_course(markup.line)[0]
    runs_first_to_second = as_written[0] == drawn.path[0]
    start, end = (first_end, second_end) if runs_first_to_second else (second_end, first_end)
    markup.line.set("d", with_ends_at(markup.line.get("d") or "", start, end))
    markup.line.set("style", _with_dashes(markup.line, notation))


def with_declared_notation(plantuml_svg: str, notated: Mapping[str, NotatedRelation]) -> tuple[str, list[str]]:
    """*plantuml_svg* with every relation *notated* states drawn in its declared notation; and any warning.

    *notated* is each relation the diagram states, by key, with the aliases of its source and target and its
    declared notation. Empty — a diagram type that draws its relations in PlantUML's own notation — leaves the
    picture as it is without reading it. The reading is this call's own parse of the picture, so its markup is
    changed in place and written out whole.
    """
    if not notated:
        return plantuml_svg, []
    drawing = read_rendered_drawing(plantuml_svg)
    if isinstance(drawing, NotReadable):
        return plantuml_svg, [_warning(drawing.met)]
    picture, corrected = drawing.picture, False
    keyed = relation_keys_by_index(picture, {key: relation.ends for key, relation in notated.items()})
    try:
        for index, drawn_as in sorted(keyed.items()):
            drawn, declared = picture.relations[index], notated[drawn_as.key].notation
            if notation_drawn(drawn, turned=drawn_as.turned) == declared:
                continue
            markers = (declared.target, declared.source) if drawn_as.turned else (declared.source, declared.target)
            _redrawn(drawing.relations[index], drawn, markers, _end_frames(drawn, picture), declared)
            corrected = True
    except Unreadable as unreadable:
        return plantuml_svg, [_warning(unreadable.met)]
    except UnreadablePath as unreadable:
        return plantuml_svg, [_warning(str(unreadable))]
    return (written_svg(drawing.root), []) if corrected else (plantuml_svg, [])
