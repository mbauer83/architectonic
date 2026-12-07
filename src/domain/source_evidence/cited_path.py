"""A cited path — one entry of `Source Paths` — read and written in one place.

The syntax, relative to the root of the cited repository and `/`-separated:

* a file: `src/shop/cart.py`
* a directory, ending in `/`: `src/shop/` — it covers everything under it
* a file with a line range: `src/shop/cart.py#L10-L42`, or one line `src/shop/cart.py#L10`

Refused, each with its reason: an empty path, a path from the root (`/src`), a backslash, an empty
segment (`src//shop`), a `.` or `..` segment, a glob (`*`, `?`), a range on a directory, and any other
use of `#`. A range counts from line 1 and does not run backwards.

`read_cited_path` and `written` are a pair, and the round trip over everything the syntax permits is
tested as a pair: what one writes, the other reads back as the same citation. `covers` answers the
question the by-path read asks of a citation.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import TypeAlias

#: Where a line range begins, and its form: `L<first>` or `L<first>-L<last>`.
_RANGE_MARKER = "#"
_LINE_RANGE = re.compile(r"\AL(?P<first>[1-9][0-9]*)(?:-L(?P<last>[1-9][0-9]*))?\Z")
_DIRECTORY_MARK = "/"
_GLOB_CHARACTERS = frozenset("*?")
_RELATIVE_SEGMENTS = frozenset({".", ".."})


@dataclass(frozen=True)
class LineRange:
    """Lines *first* to *last* of a file, both included, counted from 1."""

    first: int
    last: int


@dataclass(frozen=True)
class CitedPath:
    """A path in the cited repository: a file, a directory, or a range of a file's lines.

    `path` never ends in `/`; whether it names a directory is `is_directory`.
    """

    path: str
    is_directory: bool = False
    lines: LineRange | None = None


@dataclass(frozen=True)
class UnreadableCitation:
    """A `Source Paths` entry the syntax does not permit, and why."""

    text: str
    reason: str


CitationReading: TypeAlias = CitedPath | UnreadableCitation


def _range_of(text: str) -> LineRange | str:
    match = _LINE_RANGE.match(text)
    if match is None:
        return "a '#' may only open a line range, written #L10 or #L10-L42"
    first = int(match["first"])
    last = int(match["last"] or first)
    return LineRange(first, last) if last >= first else "a line range may not run backwards"


def _path_refusal(path: str) -> str | None:
    if not path:
        return "the path is empty"
    if path.startswith(_DIRECTORY_MARK):
        return "a path is relative to the repository root and may not begin with '/'"
    if "\\" in path:
        return "a path is separated by '/', never by '\\'"
    if _GLOB_CHARACTERS & set(path):
        return "a path may not hold a glob; cite the directory instead"
    segments = path.removesuffix(_DIRECTORY_MARK).split(_DIRECTORY_MARK)
    if any(not segment for segment in segments):
        return "a path may not hold an empty segment"
    if _RELATIVE_SEGMENTS & set(segments):
        return "a path may not hold a '.' or '..' segment"
    return None


def read_cited_path(text: str) -> CitationReading:
    """The citation *text* writes, or why the syntax does not permit it."""
    path, marker, range_text = text.partition(_RANGE_MARKER)
    refusal = _path_refusal(path)
    if refusal is not None:
        return UnreadableCitation(text, refusal)
    is_directory = path.endswith(_DIRECTORY_MARK)
    if not marker:
        return CitedPath(path.removesuffix(_DIRECTORY_MARK), is_directory)
    if is_directory:
        return UnreadableCitation(text, "a line range cites a file, not a directory")
    lines = _range_of(range_text)
    if isinstance(lines, str):
        return UnreadableCitation(text, lines)
    return CitedPath(path, lines=lines)


def written(cited: CitedPath) -> str:
    """*cited* as a `Source Paths` entry."""
    if cited.is_directory:
        return f"{cited.path}{_DIRECTORY_MARK}"
    if cited.lines is None:
        return cited.path
    first, last = cited.lines.first, cited.lines.last
    span = f"L{first}" if first == last else f"L{first}-L{last}"
    return f"{cited.path}{_RANGE_MARKER}{span}"


def covers(cited: CitedPath, file_path: str) -> bool:
    """Whether *cited* cites the file at *file_path*, a path relative to the same repository root.

    A directory covers every file under it; a file, with or without a range, covers itself.
    """
    if cited.is_directory:
        return file_path.startswith(f"{cited.path}{_DIRECTORY_MARK}")
    return file_path == cited.path
