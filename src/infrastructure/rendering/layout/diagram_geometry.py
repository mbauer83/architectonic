"""What the diagram canvas is given to draw a diagram from: PlantUML's picture of it, read, with its joins made.

Nothing is read here that the product does not already read. The picture comes through the one reader
of PlantUML's structure (`plantuml_svg_reader`); which instance, grouping and stated relation each
shape and line is comes through the joins the composer makes (`diagram_layout_statement`,
`box_identities`, `relation_identities`); a box's title band and an element's outside label are the
text regions the router keeps out of (`text_clearance`); what each is drawn with is PlantUML's own
markup of it (`drawing`). This module only writes those answers down as plain values a browser can
take, so the canvas draws exactly what the composer would arrange, as the composer would draw it.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from pathlib import Path
from typing import Any

from src.application.modeling.diagram_identities import StatedAlias, aliases_of
from src.application.modeling.diagram_layout_statement import (
    DeclaresElementKinds,
    joined_to_its_picture,
    stated_layout,
)
from src.domain.diagrams.authored_groupings import GroupingRule
from src.domain.diagrams.diagram_type_field import diagram_type_of
from src.domain.diagrams.layout.arrange_intents import ArrangeIntent, arranges
from src.domain.diagrams.layout.geometry import Extent, Point
from src.domain.diagrams.layout.laid_out_diagram import LaidOutDiagram
from src.domain.diagrams.layout.layout_block import LAYOUT_KEY, Layout, layout_as_written, read_layout
from src.domain.diagrams.layout.rendered_picture import (
    DrawnBox,
    DrawnElement,
    DrawnRelation,
    MeasuredWord,
    NotReadable,
    RenderedPicture,
    text_of,
)
from src.domain.diagrams.layout.route_quality import square_course
from src.domain.diagrams.layout.text_clearance import padded, text_extent, title_band
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.rendering.layout._svg_drawing import Unreadable
from src.infrastructure.rendering.layout._svg_relations import RelationMarkup
from src.infrastructure.rendering.layout.box_identities import box_keys_by_alias, computed_box_rules
from src.infrastructure.rendering.layout.composer import arrangement_for, diagram_extent_drawn, diagram_extent_now
from src.infrastructure.rendering.layout.diagram_picture import NotDrawn, measure_composition, plantuml_svg
from src.infrastructure.rendering.layout.drawing_wire import node_of, relation_drawing
from src.infrastructure.rendering.layout.membership_placement import with_new_members
from src.infrastructure.rendering.layout.plantuml_svg_reader import (
    RenderedDrawing,
    read_rendered_drawing,
    relation_text_for,
)
from src.infrastructure.rendering.layout.relation_identities import DrawnAs, relation_keys_by_index
from src.infrastructure.rendering.layout.shape_drawing import least_heights, least_width
from src.infrastructure.rendering.layout.svg_markup import drawn_extent
from src.infrastructure.rendering.stated_aliases import aliases_stated_at
from src.infrastructure.write.artifact_write.parse_existing import ParsedDiagram

type Wire = dict[str, object]


def _extent(extent: Extent | None) -> Wire | None:
    if extent is None:
        return None
    return {"left": extent.left, "top": extent.top, "right": extent.right, "bottom": extent.bottom}


def _words(words: Sequence[MeasuredWord]) -> list[Wire]:
    return [{"text": word.text, "x": word.start.x, "y": word.start.y, "width": word.width} for word in words]


def _point(point: Point) -> list[float]:
    return [point.x, point.y]


def _element(element: DrawnElement, diagram: LaidOutDiagram, drawing: RenderedDrawing) -> Wire:
    label = text_extent(element.words)
    outside = label is not None and not element.extent.encloses(label)
    return {
        "alias": element.alias,
        "key": diagram.instance_by_alias.get(element.alias),
        "label": element.label,
        "extent": _extent(element.extent),
        "inside": element.inside,
        "words": _words(element.words),
        # A label set outside its outline — an actor's, below it — is text a route keeps out of.
        "outside_label": _extent(padded(label)) if outside and label is not None else None,
        # The narrowest it may be sized: a resize sets its label again a word at a time and never breaks one.
        "least_width": least_width(drawing.shapes[element.alias], element.extent),
        # And the least height at each width: narrower, the label is set on more lines.
        "least_heights": least_heights(drawing.shapes[element.alias], element.extent),
        "drawing": node_of(drawing.shapes[element.alias]),
    }


def _box(
    box: DrawnBox, diagram: LaidOutDiagram, keys: Mapping[str, str], rules: Mapping[str, GroupingRule],
    drawing: RenderedDrawing,
) -> Wire:
    kind = box.kind(element_aliases=diagram.instance_by_alias)
    rule = rules.get(box.alias)
    instance = diagram.instance_by_alias.get(box.alias)
    title = text_extent(box.words)
    return {
        "alias": box.alias,
        "kind": kind.value,
        # An element holding its parts is placed as an element is; every other box by its box key.
        "section": "elements" if instance is not None else "boxes",
        "key": instance if instance is not None else keys.get(box.alias),
        # Every box by what it is called, an element holding its parts included: the stereotype PlantUML sets
        # with the name is how the box is drawn, and the canvas names a box to its reader by this.
        "label": box.title,
        "extent": _extent(box.extent),
        "inside": box.inside,
        "words": _words(box.words),
        "title_band": _extent(title_band(box.extent, title)) if title is not None else None,
        # What a computed box admits, as a stated grouping's rule is written: what may be added to it.
        "rule": {rule.kind: rule.value} if rule is not None else None,
        "drawing": node_of(drawing.shapes[box.alias]),
    }


def _relation(
    index: int, relation: DrawnRelation, drawn_as: DrawnAs | None, markup: RelationMarkup, picture: RenderedPicture
) -> Wire:
    turned = drawn_as is not None and drawn_as.turned
    source, target = relation.ends[::-1] if turned else relation.ends
    marks = (bool(relation.first_marks), bool(relation.second_marks))
    course = square_course(relation.path)
    label = text_extent(relation.every_word)
    return {
        "index": index,
        "key": drawn_as.key if drawn_as is not None else None,
        "source": source,
        "target": target,
        "decorated": [marks[1], marks[0]] if turned else [marks[0], marks[1]],
        "course": [_point(point) for point in (course[::-1] if turned else course)],
        "label": text_of(relation.every_word),
        "label_size": [label.width, label.height] if label is not None else None,
        "drawing": relation_drawing(markup, relation, picture, turned=turned),
    }


def _surround(drawing: RenderedDrawing) -> Wire:
    """What PlantUML draws round the diagram — its title, its legend — with where each is drawn, and what the
    diagram occupied when they were drawn: what the layout surround route carries them from as it is arranged."""
    return {
        "drawn": _extent(diagram_extent_drawn(drawing)),
        "parts": [
            {"drawing": node_of(part), "extent": _extent(extent)}
            for part in drawing.chrome if (extent := drawn_extent(part)) is not None
        ],
    }


def geometry_of(drawing: RenderedDrawing, diagram: LaidOutDiagram) -> Wire:
    """A picture as the canvas draws it: every shape and line where PlantUML put it, named as a layout names it,
    with PlantUML's own drawing of each — and of the backdrop behind them — to draw it with."""
    picture = drawing.picture
    keys = box_keys_by_alias(picture, diagram)
    rules = computed_box_rules(picture, diagram)
    drawn_as = relation_keys_by_index(picture, diagram.relations)
    return {
        "canvas": _extent(picture.canvas),
        "backdrop": [node_of(part) for part in drawing.backdrop],
        "surround": _surround(drawing),
        "elements": [_element(element, diagram, drawing) for element in picture.elements.values()],
        "boxes": [_box(box, diagram, keys, rules, drawing) for box in picture.boxes.values()],
        "relations": [
            _relation(index, relation, drawn_as.get(index), markup, picture)
            for index, (relation, markup) in enumerate(zip(picture.relations, drawing.relations, strict=True))
        ],
    }


def diagram_geometry(
    plantuml_svg: str, frontmatter: Mapping[str, object], ontology: DeclaresElementKinds, stated_alias: StatedAlias,
    *, arrangement: dict[str, Any] | None = None, previous: frozenset[str] = frozenset(),
    repo_root: Path | None = None, as_arranged: bool = False,
) -> Wire | NotReadable:
    """The canvas's geometry of the diagram *frontmatter* states, from PlantUML's own picture of it: each
    element keyed under the alias its record states (*stated_alias*), which the picture declares it under.

    The canvas lays the stated layout over that picture itself. *as_arranged* answers each element and box,
    and the canvas, where the composed picture draws them under the stated layout instead (`arrangement_for`): what
    a reader without the canvas states positions and routes against."""
    try:
        layout = read_layout(arrangement) if arrangement else Layout()
        diagram = joined_to_its_picture(frontmatter, layout, ontology, stated_alias, repo_root=repo_root)
        drawing = read_rendered_drawing(plantuml_svg, relation_text=relation_text_for(diagram))
        if isinstance(drawing, NotReadable):
            return drawing
        result = geometry_of(drawing, diagram)
        if as_arranged and (stated := stated_layout(frontmatter)) is not None:
            laid = joined_to_its_picture(frontmatter, stated, ontology, stated_alias, repo_root=repo_root)
            result = _where_arranged(result, drawing, laid)
        if arrangement:
            new = frozenset(diagram.instance_by_alias.values()) - previous
            result["layout"] = layout_as_written(with_new_members(drawing.picture, diagram, new))
        return result
    except Unreadable as unreadable:
        return NotReadable(met=unreadable.met)


def _where_arranged(wire: Wire, drawing: RenderedDrawing, laid: LaidOutDiagram) -> Wire:
    """*wire* with every element's and box's extent, and the canvas, as the composed picture draws them."""
    now = arrangement_for(drawing, laid)
    placed = {**now.boxes, **now.elements}

    def moved(rows: object) -> list[Wire]:
        return [
            row | ({"extent": _extent(placed[row["alias"]])} if row.get("alias") in placed else {})
            for row in (rows if isinstance(rows, list) else [])
        ]

    return wire | {
        "canvas": _extent(diagram_extent_now(drawing, now)),
        "elements": moved(wire["elements"]), "boxes": moved(wire["boxes"]),
    }


def stored_geometry(
    parsed: ParsedDiagram, artifact_id: str, root: Path, ontology: DeclaresElementKinds, *, as_arranged: bool = False,
) -> Wire:
    """The geometry of a stored diagram as it is drawn now; *as_arranged* as `diagram_geometry` says."""
    return geometry_response(
        parsed.puml_body, artifact_id, dict(parsed.frontmatter), root, ontology, as_arranged=as_arranged,
    )


def geometry_response(
    puml: str, artifact_id: str, frontmatter: Mapping[str, object], root: Path, ontology: DeclaresElementKinds,
    *, generated: bool = False, arrangement: dict[str, Any] | None = None, previous: frozenset[str] = frozenset(),
    restyle_prepared: Callable[[str], str] | None = None, proposed: Sequence[EntityRecord] = (),
    as_arranged: bool = False,
) -> Wire:
    """The geometry of *puml*, stored or composed (*generated*); raises ValueError when it cannot be drawn.

    *proposed* are the elements a composed picture draws that the repository does not hold yet.

    With an *arrangement*, members not in *previous* are placed and the returned layout replaces the stored one.
    *restyle_prepared* restyles the prepared body, as a reading that turns the element kinds down does.
    """
    diagram_type = diagram_type_of(frontmatter)
    try:
        svg = (
            measure_composition(puml, root, diagram_type, restyle_prepared)[1] if generated
            else plantuml_svg(puml, root, diagram_type, restyle_prepared)
        )
    except NotDrawn as refusal:
        raise ValueError(str(refusal)) from refusal
    stated_alias = aliases_of(proposed, aliases_stated_at(root))
    geometry = diagram_geometry(
        svg, frontmatter, ontology, stated_alias, arrangement=arrangement, previous=previous, repo_root=root,
        as_arranged=as_arranged,
    )
    if isinstance(geometry, NotReadable):
        raise ValueError(f"This diagram's picture cannot be arranged: {geometry.met}")
    stored = frontmatter.get(LAYOUT_KEY)
    return {
        "artifact_id": str(frontmatter.get("artifact-id", artifact_id)),
        "name": str(frontmatter.get("name") or artifact_id),
        **({"layout": stored} if isinstance(stored, dict) and stored else {}),
        **geometry,
    }


#: The size of the picture of nothing: room to start sketching in.
_EMPTY_CANVAS = {"left": 0.0, "top": 0.0, "right": 960.0, "bottom": 560.0}


def empty_geometry(artifact_id: str, name: str) -> dict[str, Any]:
    """The geometry of a picture that draws nothing: a canvas to start on, and no shape, box or line."""
    return {
        "artifact_id": artifact_id, "name": name, "canvas": dict(_EMPTY_CANVAS), "backdrop": [],
        "surround": {"drawn": dict(_EMPTY_CANVAS), "parts": []}, "elements": [], "boxes": [], "relations": [],
    }


def drawn_extents(geometry: Mapping[str, object]) -> dict[str, Extent]:
    """Each element's extent as the geometry read draws it, by its layout key: the sizes a layout entry omits."""
    found: dict[str, Extent] = {}
    elements = geometry.get("elements")
    for element in elements if isinstance(elements, list) else []:
        key, extent = element.get("key"), element.get("extent")
        if isinstance(key, str) and isinstance(extent, Mapping):
            found[key] = Extent(extent["left"], extent["top"], extent["right"], extent["bottom"])
    return found


def measure_intents(
    intents: Sequence[ArrangeIntent], parsed: ParsedDiagram, artifact_id: str, root: Path,
    ontology: DeclaresElementKinds,
) -> dict[str, Extent]:
    """Measure sizes the layout omits, drawing nothing for intents that state no geometry."""
    return drawn_extents(stored_geometry(parsed, artifact_id, root, ontology)) if arranges(intents) else {}
