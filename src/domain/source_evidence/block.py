"""The source-evidence block: its three attributes, and what the unit requires of them.

The block is three declared attributes rather than one structured value, because every surface — the
Properties codec, the index, REST, MCP and the GUI's property editor — already carries strings and
string lists, and a connection's metadata block carries the same keys. What makes them one unit is
stated here and nowhere else, so the verifier, the lift preview and any later reader ask the same
function:

* `Source Repository` alone is a valid block.
* `Source Revision` and `Source Paths` each need `Source Repository`: a revision or a path of no
  repository cites nothing.
* Each path is written in the cited-path syntax (`cited_path`), which permits no glob.
* A line range needs `Source Revision`: a range without a pin means nothing after the next commit.

`Source Revision`'s own form — a full commit hash, never a tag or a branch, because those move — is
a constraint of the attribute and is declared as its schema pattern from `FULL_COMMIT_HASH_PATTERN`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

from src.domain.ontology_representation.property_value import decode_lenient
from src.domain.source_evidence.cited_path import CitedPath, UnreadableCitation, read_cited_path

SOURCE_REPOSITORY = "Source Repository"
SOURCE_REVISION = "Source Revision"
SOURCE_PATHS = "Source Paths"

#: The block's attributes in the order an author reads them.
BLOCK_ATTRIBUTES: tuple[str, ...] = (SOURCE_REPOSITORY, SOURCE_REVISION, SOURCE_PATHS)

#: A full commit hash as git writes it: forty lowercase hexadecimal characters. Declared as the
#: `Source Revision` attribute's schema pattern, so the editor and the verifier refuse the same values.
FULL_COMMIT_HASH_PATTERN = "^[0-9a-f]{40}$"

#: The type `Source Paths` is declared with: a list of strings.
SOURCE_PATHS_TYPE: dict[str, object] = {"type": "array", "items": {"type": "string"}}


@dataclass(frozen=True)
class StatedWithoutRepository:
    """A revision or paths are stated and no repository is: the citation names nothing."""

    attribute: str


@dataclass(frozen=True)
class RangeWithoutRevision:
    """A path cites a range of lines and no revision pins it."""

    path: str


SourceEvidenceBreach: TypeAlias = StatedWithoutRepository | UnreadableCitation | RangeWithoutRevision


def _is_stated(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list | tuple):
        return bool(value)
    return value is not None


def stated_paths(values: Mapping[str, object]) -> tuple[str, ...]:
    """The `Source Paths` entries *values* state, as text.

    A connection's metadata block holds them as a list. An element's Properties cell is a list once it
    has been decoded by its schema, and still the cell's text where it has not — the artifact index reads
    Properties without the repository's schemata — so the cell is decoded here through the property codec
    by the type the block declares. A value that is neither is no list of paths.
    """
    paths = values.get(SOURCE_PATHS)
    if isinstance(paths, str):
        paths, refusal = decode_lenient(paths, dict(SOURCE_PATHS_TYPE))
        if refusal is not None:
            return ()
    return tuple(str(path) for path in paths) if isinstance(paths, list | tuple) else ()


def _path_breaches(values: Mapping[str, object]) -> tuple[SourceEvidenceBreach, ...]:
    paths = stated_paths(values)
    readings = [read_cited_path(str(text)) for text in paths]
    pinned = _is_stated(values.get(SOURCE_REVISION))
    unreadable = tuple(reading for reading in readings if isinstance(reading, UnreadableCitation))
    unpinned = tuple(
        RangeWithoutRevision(str(text))
        for text, reading in zip(paths, readings, strict=True)
        if isinstance(reading, CitedPath) and reading.lines is not None and not pinned
    )
    return unreadable + unpinned


def block_breaches(values: Mapping[str, object]) -> tuple[SourceEvidenceBreach, ...]:
    """What the source-evidence block stated in *values* breaks of the unit's rules.

    *values* are an element's decoded attributes or a connection's metadata block. A block nobody
    stated breaks nothing. The repository's absence comes first, then each path the syntax refuses,
    then each range no revision pins.
    """
    unanchored: tuple[SourceEvidenceBreach, ...] = () if _is_stated(values.get(SOURCE_REPOSITORY)) else tuple(
        StatedWithoutRepository(attribute)
        for attribute in (SOURCE_REVISION, SOURCE_PATHS)
        if _is_stated(values.get(attribute))
    )
    return unanchored + _path_breaches(values)
