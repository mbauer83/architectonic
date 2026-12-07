"""Legend rows for marks any notation draws: a section heading, a relation's line, a mark against its meaning.

Vocabulary-free. A relation's line is drawn from its declared `RelationNotation` — line style and the
marker at each end — which is structural, so every diagram type that declares one explains its lines
the same way and in the same characters. Which marks a diagram draws, and what each is called, are the
type's to say; this module only writes them as rows.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from src.domain.diagrams.legend import LegendCell, LegendRow
from src.domain.ontology_representation.relation_notation import RelationNotation

#: What each end marker is *drawn* as. Glyphs rather than words, because a legend that says "hollow
#: triangle" makes a reader translate before they can match it to the picture — and the whole point of
#: a legend is to be matched against the picture. Verified as rendered by the pinned PlantUML: every
#: one of these appears legibly in a table cell.
MARKER_GLYPHS: Mapping[str, str] = {
    "none": "",
    "open-arrow": "→",
    "filled-arrow": "▶",
    "hollow-triangle": "▷",
    "filled-diamond": "◆",
    "hollow-diamond": "◇",
    "ball": "●",
}

#: The line itself, three characters wide so the style is readable at a glance.
LINE_GLYPHS: Mapping[str, str] = {"solid": "───", "dashed": "╌╌╌", "dotted": "┈┈┈"}


def kind_label(name: str, declared: Mapping[str, str] | None = None) -> str:
    """A declared kind's name as a legend shows it: the label its ontology states, else its words title-cased.

    *declared* is keyed by the spaced lower-case form, as `DrawnDiagram.type_labels` is.
    """
    words = name.replace("_", " ").replace("-", " ").lower()
    stated = (declared or {}).get(words)
    return stated if stated else " ".join(word[:1].upper() + word[1:] for word in words.split(" "))


def grouped_by_mark(marks: Sequence[tuple[str, str]]) -> tuple[tuple[str, str], ...]:
    """*marks* with the meanings of one mark joined on one row, in first-seen order.

    A mark drawn for two kinds alike is one fact about the picture: two rows with the same mark would
    imply a distinction the drawing does not carry.
    """
    grouped: dict[str, list[str]] = {}
    for glyph, meaning in marks:
        if meaning not in grouped.setdefault(glyph, []):
            grouped[glyph].append(meaning)
    return tuple((glyph, ", ".join(meanings)) for glyph, meanings in grouped.items())


def heading(*labels: str) -> LegendRow:
    """A section's heading row: what its marks are, and what they stand for."""
    return LegendRow(tuple(LegendCell(text=label) for label in labels), heading=True)


def relation_glyph(notation: RelationNotation) -> str:
    """The relationship as it is drawn: source marker, line, target marker.

    A mirrored source marker would be truer still — a filled diamond points the same way either end,
    but an arrowhead does not — and the glyph set has no reversed arrowhead that renders reliably. The
    markers the shipped notations put at a *source* are the diamonds and the ball, all symmetric, so
    the composition is faithful for every notation declared.
    """
    return (
        f"{MARKER_GLYPHS.get(notation.source, '')}"
        f"{LINE_GLYPHS.get(notation.line, '───')}"
        f"{MARKER_GLYPHS.get(notation.target, '')}"
    )


def relation_rows(labelled: Mapping[str, RelationNotation], *, means: str = "relationship") -> tuple[LegendRow, ...]:
    """One row per relation drawn, its line against its name, in the order given; nothing when none is drawn."""
    return mark_rows(
        tuple((relation_glyph(notation), label) for label, notation in labelled.items()), mark="line", means=means
    )


def mark_rows(marks: Sequence[tuple[str, str]], *, mark: str, means: str) -> tuple[LegendRow, ...]:
    """A section of `(mark, meaning)` rows under a `mark | means` heading; nothing when there are none."""
    rows = tuple(LegendRow((LegendCell(text=glyph), LegendCell(text=meaning))) for glyph, meaning in marks)
    return (heading(mark, means), *rows) if rows else ()


def colour_rows(fills: Mapping[str, str], *, means: str) -> tuple[LegendRow, ...]:
    """One row per colour in use, given as label → `#rrggbb`.

    Taken as a mapping rather than computed here, because *what* a colour means depends on why the
    diagram is coloured: by default a fill says which kind of element this is, and under an ad-hoc
    reading it says where an attribute's value sits. The caller knows which question is being asked,
    and *means* is how the heading says so — a legend headed "element kind" beside a heat map would be
    describing the wrong question.

    Grouped **by colour**, not by label. Two element kinds in one domain are drawn the same colour, so
    listing each separately gives a reader two rows with identical swatches and no way to tell which
    row explains the box in front of them — the colour is the mark, and the mark is what a legend row
    is about.
    """
    grouped: dict[str, list[str]] = {}
    for label, fill in fills.items():
        if fill:
            grouped.setdefault(fill, []).append(label)
    if not grouped:
        return ()
    return (heading("colour", means), *(
        LegendRow((LegendCell(fill=fill), LegendCell(text=", ".join(labels))))
        for fill, labels in grouped.items()
    ))
