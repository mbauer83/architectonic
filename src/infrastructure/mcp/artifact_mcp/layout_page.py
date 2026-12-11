"""One page of what arranging a diagram needs, as `artifact_query_diagram_layout` answers it.

**The page is of what the diagram draws.** A diagram's elements, boxes and relations grow with the
diagram, and so does the layout stored for them, so the whole arrangement in one answer was refused for
a diagram of three dozen elements and nothing narrowed it. A row is one drawn thing, named by the
`part` it is (`element`, `box`, `relation`) and its layout key; the walk runs elements, then boxes, then
relations, each by key, and `limit` and `cursor` count rows.

**The stored layout travels with the rows it is about.** `layout` holds, section by section, the stored
entries of the keys its page names — what a layout patch states as `based_on` — so it is bounded by the
page as the rows are, the way a page of findings states only its own messages. A stored entry naming
nothing the diagram draws is a row of its own (`part: stored`), after everything drawn, so no entry of
the block is lost between two pages. The grid is the block's own and is stated on every page.

What is the diagram's rather than a row's — its name, canvas and revision, and how many of each part
it draws — is stated on every page.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from src.application.response_shaping import page_body, project
from src.domain.paging import PageRequest, SortKey, page_in_order

#: The parts of a diagram in the order the walk reads them, and the list of the geometry each is read from.
_PARTS: tuple[tuple[str, str], ...] = (("element", "elements"), ("box", "boxes"), ("relation", "relations"))
#: A stored layout entry that names nothing the diagram draws.
STORED_ONLY = "stored"
#: The sections of a layout block whose entries are by layout key.
_KEYED_SECTIONS: tuple[str, ...] = ("elements", "boxes", "relations", "z")


@dataclass(frozen=True)
class _Drawn:
    """One row of the walk, and where it stands in it."""

    rank: int
    ordinal: int
    row: Mapping[str, object]

    @property
    def position(self) -> SortKey:
        return (str(self.rank), str(self.row["key"]), f"{self.ordinal:06d}")


def _stored_sections(arrangement: Mapping[str, Any]) -> dict[str, Mapping[str, object]]:
    layout = arrangement.get("layout")
    stored = layout if isinstance(layout, Mapping) else {}
    return {
        section: entries
        for section in _KEYED_SECTIONS
        if isinstance(entries := stored.get(section), Mapping) and entries
    }


def _stored_only(
    sections: Mapping[str, Mapping[str, object]], drawn_keys: frozenset[str],
) -> Iterator[dict[str, object]]:
    """A row for each key the stored layout names that nothing drawn has, with the sections naming it."""
    named: dict[str, list[str]] = {}
    for section, entries in sections.items():
        for key in entries:
            if key not in drawn_keys:
                named.setdefault(str(key), []).append(section)
    return ({"part": STORED_ONLY, "key": key, "sections": held} for key, held in named.items())


def _walk(arrangement: Mapping[str, Any], sections: Mapping[str, Mapping[str, object]]) -> list[_Drawn]:
    drawn = [
        _Drawn(rank, ordinal, {"part": part, **row})
        for rank, (part, listed) in enumerate(_PARTS)
        for ordinal, row in enumerate(arrangement[listed])
    ]
    keys = frozenset(str(one.row["key"]) for one in drawn)
    return [
        *drawn,
        *(_Drawn(len(_PARTS), ordinal, row) for ordinal, row in enumerate(_stored_only(sections, keys))),
    ]


def _stored_for(
    sections: Mapping[str, Mapping[str, object]], keys: frozenset[str],
) -> dict[str, dict[str, object]]:
    held = {
        section: {key: entry for key, entry in entries.items() if key in keys}
        for section, entries in sections.items()
    }
    return {section: entries for section, entries in held.items() if entries}


def arrangement_page(
    arrangement: Mapping[str, Any], request: PageRequest, fields: Sequence[str] | None,
) -> dict[str, object]:
    """The page `request` asks for of an arrangement (`layout_tools.arrangement_of`), each row narrowed
    to `fields`, with the stored layout entries of the keys the page names."""
    sections = _stored_sections(arrangement)
    cut = page_in_order(_walk(arrangement, sections), key=lambda one: one.position, request=request)
    rows = [one.row for one in cut.items]
    stored = _stored_for(sections, frozenset(str(row["key"]) for row in rows))
    layout = arrangement.get("layout")
    grid = {"grid": layout["grid"]} if isinstance(layout, Mapping) and "grid" in layout else {}
    return {
        **{key: arrangement[key] for key in ("artifact_id", "name", "canvas")},
        "counts": {listed: len(arrangement[listed]) for _part, listed in _PARTS},
        **page_body(cut),
        "items": [project(row, fields) for row in rows],
        **({"layout": {**grid, **stored}} if "layout" in arrangement else {}),
    }
