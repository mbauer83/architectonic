"""A diagram's picture rebuilt for a portable file: what it draws, and nothing of how it was written.

PlantUML's SVG carries its own source — `<?plantuml-src …?>`, the whole body deflated, commented-out lines
and notes included — and comments and `data-source-line` beside every group. A picture handed on as drawn
hands on the body. It may also carry what a stored body or an icon put there: a link, an event attribute,
an external image. In the product, the GUI's sanitiser sees a picture before it is shown; a file opened
from disk is seen by nothing.

So the picture is rebuilt by the one construction the product has for an SVG it did not write
(`icons.svg_sanitiser`), from a list named here: the icon list, plus what the reader's mapping finds a
drawn element and a drawn relation by (`id`, `class`, `<title>`, the `data-entity*` and
`data-qualified-name` attributes) and PlantUML's text-fitting attributes. An `<a>` keeps only the
renderers' `arch://` sentinel, which the reader reads and then disarms; every other link is dropped.
Processing instructions and comments are not elements, so a construction never carries them.
"""

from __future__ import annotations

from src.infrastructure.icons._svg_allow_list import ICON_ALLOW_LIST, SvgAllowList
from src.infrastructure.icons.raster_codec import reencode_embedded
from src.infrastructure.icons.svg_sanitiser import sanitise_svg
from src.infrastructure.rendering.sentinel_links import sentinel_target

#: The attributes the reader's element mapping reads (`graphvizElementMapping.ts`, `c4ElementMapping.ts`).
_MAPPED_BY = frozenset({"data-entity", "data-entity-1", "data-entity-2", "data-entity-uid", "data-qualified-name"})

#: A large layered view is some thousands of elements; the bound is the file's, not a logo's.
_MAX_ELEMENTS = 200_000

PORTABLE_PICTURE = SvgAllowList(
    elements=ICON_ALLOW_LIST.elements | {"a", "title"},
    descriptive=ICON_ALLOW_LIST.descriptive - {"title"},
    attributes=ICON_ALLOW_LIST.attributes | _MAPPED_BY | {"textLength", "lengthAdjust"},
    css_properties=ICON_ALLOW_LIST.css_properties,
    max_elements=_MAX_ELEMENTS,
    link_kept=lambda href: sentinel_target(href) is not None,
)


def portable_picture(svg: bytes) -> str:
    """*svg* rebuilt for a portable file. Raises `SvgRefusedError` where it is not an SVG this can rebuild."""
    return sanitise_svg(svg, reencode_embedded, PORTABLE_PICTURE).markup
