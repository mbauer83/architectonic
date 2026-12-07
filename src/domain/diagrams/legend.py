"""A diagram's legend as its type answers it: what a reader asks a picture to explain, and the answer.

Every diagram type explains its own notation, because only the type knows which marks it draws and what
they stand for — an ArchiMate view reads its stereotypes and glyphs, a data-type diagram its classifier
spots and relation lines, a C4 view hands the question to the legend its notation library already draws.
A generic surface asks the type (`DiagramTypeModule.reading_legend`) and composes the answer with what
the reader's own colouring adds; it never names a type's marks.

**Only what is drawn.** A type answers for the kinds this one diagram draws, never for every kind it
declares: a legend of everything declared is a catalogue, and a reader cannot tell which of its rows are
about the picture in front of them. The same convention every legend in this product keeps.

The rows are values, not syntax: a row is cells, and a cell is a swatch, a glyph or text. How a block of
them is written for PlantUML is `src.application.puml_legend`'s.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path


@dataclass(frozen=True)
class LegendCell:
    """One cell: a swatch, a glyph, or text. Whichever is set decides what the cell shows."""

    text: str = ""
    #: A `#rrggbb` fill, making this cell a colour swatch — or, with text, the colour behind it.
    fill: str = ""
    #: A sprite *name* — the glyph is drawn by the same sprite the elements use, so a legend cannot
    #: show a glyph the picture does not.
    sprite: str = ""


@dataclass(frozen=True)
class LegendRow:
    cells: tuple[LegendCell, ...]
    #: A heading row. Needed because several sections share one table: without them a reader sees
    #: "rounded corners | capability" with nothing saying that the row is about shape.
    heading: bool = False


@dataclass(frozen=True)
class DrawnDiagram:
    """One stored diagram as a legend is asked about it: what it draws, and what the catalogues say of it.

    Assembled once by the surface that offers the legend and the surface that draws it, so a control
    offered from one reading and a legend drawn from another cannot disagree.
    """

    #: The body as stored: what the diagram draws before any reading restyles it.
    authored: str
    #: The body as the reader sees it, restyled by their reading. A legend explains this picture.
    shown: str
    repo_root: Path
    #: Every alias the stored body declares: what it draws, by the names its relations use.
    declared_aliases: frozenset[str] = frozenset()
    #: The diagram's own statements: its `diagram-entities` and its diagram-local `connections`.
    diagram_entities: Mapping[str, object] = field(default_factory=dict)
    diagram_connections: Sequence[Mapping[str, object]] = ()
    #: Each model relation the diagram records, as `(connection_type, source_alias, target_alias)`.
    placed_connections: Sequence[tuple[str, str, str]] = ()
    #: Every known relation type's declared notation (`relation_notation`), as the catalogue serves it.
    relation_notations: Mapping[str, Mapping[str, str]] = field(default_factory=dict)
    #: What each element type is called where its own name is not it, keyed by the spaced lower-case form.
    type_labels: Mapping[str, str] = field(default_factory=dict)
    #: The reader turned the element-kind colouring down, so a kind's swatch is the colour it is drawn in.
    kinds_muted: bool = False


@dataclass(frozen=True)
class DiagramLegend:
    """What a type explains about one diagram: rows of the product's legend table, or a legend of its own.

    *own_block* is a legend the type's notation library draws itself — C4-PlantUML's `SHOW_LEGEND` — and,
    being the one legend PlantUML draws for the diagram, it is given the block whole. A type answers one or
    the other; both empty means the diagram draws nothing to explain.
    """

    rows: tuple[LegendRow, ...] = ()
    own_block: str = ""

    @property
    def explains_anything(self) -> bool:
        return bool(self.rows or self.own_block)


#: The answer of a type that explains nothing.
NO_LEGEND = DiagramLegend()
