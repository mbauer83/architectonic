"""Writing a PlantUML ``legend`` block: the one place this project spells that syntax.

A legend is the only way a diagram can explain its own notation *inside the image*, which is what
makes it export with an SVG or a PNG rather than living beside them in a web page. PlantUML renders
the block outside the graph, so it costs the layout nothing — a legend drawn as real elements in a
container would be truer notation and would also let GraphViz place it wherever it liked.

**A table, because the marks are separable.** A reader turns colour, shape, glyph and arrow on and
off independently, and one drawn element carries all of its marks at once — so the marks cannot be
shown by drawing elements. A table's cells can each carry one mark: a background colour is a swatch,
a sprite reference draws the real glyph, and a line style is drawn with the characters for its markers
and its stroke. A corner shape is the one mark named in words: no character stands for "cut corners".

Vocabulary-free. A row is cells and a cell may carry a colour, a sprite or text
(`src.domain.diagrams.legend`); this module only writes them. What the rows *mean* is the caller's,
which is where the ontology lives.
"""

from __future__ import annotations

from collections.abc import Sequence

from src.domain.diagrams.legend import LegendCell, LegendRow
from src.domain.hex_colors import is_hex_color

#: Padding inside a swatch cell. A cell whose only content is a colour collapses to a few pixels
#: wide — measured — so the swatch is given a body to fill.
_SWATCH = "      "

#: Air around a cell's text. A creole table gives no control over cell padding, so the padding is the
#: content: without it every column sits hard against its dividing line.
_PAD = "  "

#: How the legend is presented.
#:
#: **The outer box goes.** PlantUML draws a border around the legend region *and* the table draws its
#: own, so a table legend arrives double-bordered and cramped. Dropping the region's border leaves the
#: dividing lines, which are the ones doing the work — they align each mark against its meaning.
#:
#: Emitted with the block rather than kept in the generated preamble, because it is a property of
#: *this* construct: a body carrying no legend should not carry a style rule for one. A body that
#: styles legends itself is overridden here, which is the right way round — the reader asked for this
#: legend, and it is not part of the authored diagram.
_STYLE = """\
<style>
legend {
  LineThickness 0
  BackgroundColor transparent
  Padding 12
  Margin 10
  FontSize 13
}
</style>"""


def spelled_cell(cell: LegendCell) -> str:
    """One cell as a creole table cell: a swatch, a glyph or text, padded.

    A fill that is not a `#rrggbb` colour is dropped, for the reason the reading-lens request refuses
    one: a cell colour is written into the block's own syntax.
    """
    colour = f"<{cell.fill}>" if cell.fill and is_hex_color(cell.fill) else ""
    if cell.sprite:
        return f"{colour}{_PAD}<${cell.sprite}{{scale=1.0}}>{_PAD}"
    if cell.text:
        return f"{colour}{_PAD}{_escaped(cell.text)}{_PAD}"
    return f"{colour}{_SWATCH}" if colour else _PAD


def _escaped(text: str) -> str:
    """Text that cannot break out of a cell.

    A `|` ends a cell and a newline ends a row, so either would turn one label into extra table — the
    same class of problem a `;` in a colour would be, and refused the same way rather than trusted.
    """
    return text.replace("|", "¦").replace("\n", " ").replace("\r", " ")


def legend_block(rows: Sequence[LegendRow], *, position: str = "bottom") -> str:
    """*rows* as a ``legend`` block, or nothing at all when there are no rows.

    Empty means empty: an author who asked for a legend of marks the diagram does not use gets no
    block rather than an empty bordered box, which would say "this diagram uses no notation".
    """
    if not rows:
        return ""
    lines = [_STYLE, f"legend {position}"]
    for row in rows:
        # No air between sections, because there is none to be had. A blank row was tried and looked
        # at: a creole table draws every cell border it has, so an empty row renders as an empty
        # *row* — a band of bordered nothing that reads as a rendering fault rather than as a
        # separator. The bold heading row is what divides the sections, and the table is tighter and
        # easier to read without the gaps.
        separator = "|=" if row.heading else "|"
        lines.append(separator + separator.join(spelled_cell(cell) for cell in row.cells) + "|")
    lines.append("endlegend")
    return "\n".join(lines) + "\n"


def with_legend(body: str, block: str) -> str:
    """*body* with *block* placed before its `@enduml`, or unchanged if there is no block.

    Before `@enduml` rather than appended, because a body ends with that line and PlantUML stops
    reading there — a legend after it is silently nothing. Inserted at the *last* one, so a body that
    quotes `@enduml` inside a label cannot end the diagram early.
    """
    if not block:
        return body
    marker = "@enduml"
    at = body.rfind(marker)
    if at == -1:
        return body + block
    return body[:at] + block + body[at:]
