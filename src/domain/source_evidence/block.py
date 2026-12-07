"""The source-evidence block: its three attributes, and what the unit requires of them.

The block is three declared attributes rather than one structured value, because every surface — the
Properties codec, the index, REST, MCP and the GUI's property editor — already carries strings and
string lists, and a connection's metadata block carries the same keys. What makes them one unit is
stated here and nowhere else, so the verifier, the lift preview and any later reader ask the same
function:

* `Source Repository` alone is a valid block.
* `Source Revision` and `Source Paths` each need `Source Repository`: a revision or a path of no
  repository cites nothing.

`Source Revision`'s own form — a full commit hash, never a tag or a branch, because those move — is
a constraint of the attribute and is declared as its schema pattern from `FULL_COMMIT_HASH_PATTERN`.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import TypeAlias

SOURCE_REPOSITORY = "Source Repository"
SOURCE_REVISION = "Source Revision"
SOURCE_PATHS = "Source Paths"

#: The block's attributes in the order an author reads them.
BLOCK_ATTRIBUTES: tuple[str, ...] = (SOURCE_REPOSITORY, SOURCE_REVISION, SOURCE_PATHS)

#: A full commit hash as git writes it: forty lowercase hexadecimal characters. Declared as the
#: `Source Revision` attribute's schema pattern, so the editor and the verifier refuse the same values.
FULL_COMMIT_HASH_PATTERN = "^[0-9a-f]{40}$"


@dataclass(frozen=True)
class StatedWithoutRepository:
    """A revision or paths are stated and no repository is: the citation names nothing."""

    attribute: str


SourceEvidenceBreach: TypeAlias = StatedWithoutRepository


def _is_stated(value: object) -> bool:
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, list | tuple):
        return bool(value)
    return value is not None


def block_breaches(values: Mapping[str, object]) -> tuple[SourceEvidenceBreach, ...]:
    """What the source-evidence block stated in *values* breaks of the unit's rules, in attribute order.

    *values* are an element's decoded attributes or a connection's metadata block. A block nobody
    stated breaks nothing.
    """
    if _is_stated(values.get(SOURCE_REPOSITORY)):
        return ()
    return tuple(
        StatedWithoutRepository(attribute)
        for attribute in (SOURCE_REVISION, SOURCE_PATHS)
        if _is_stated(values.get(attribute))
    )
