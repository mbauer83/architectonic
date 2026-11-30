"""Argument names a tool answered to before, mapped to the name it takes now.

`detail` is the one word for how much of each record a tool answers with (`response_contract.Detail`).
Two reads spelled it `mode` and two tools `return_mode`; both older names stay accepted for one minor
release, and this is the one place that maps them — every call on all four mounts passes the
`tools/call` handler that applies it, before any parameter is checked.

A retired name is mapped only where the tool takes the new name and does not take the old one
itself: `mode` is still a real argument of tools that never had a `detail`, and those keep it.
"""

from __future__ import annotations

import logging
from collections.abc import Mapping
from types import MappingProxyType

logger = logging.getLogger(__name__)

#: Each retired name, and the name it is now. The release that removes them removes this table.
RETIRED_ARGUMENT_NAMES: Mapping[str, str] = MappingProxyType({
    "mode": "detail",
    "return_mode": "detail",
})


class ConflictingArgumentNames(ValueError):
    """A call naming one argument twice, under its current name and a retired one."""


def current_argument_names(
    tool_name: str, arguments: Mapping[str, object], accepted: frozenset[str],
) -> dict[str, object]:
    """`arguments` with each retired name the tool no longer takes renamed to its current one.

    `accepted` is what the tool's input schema declares. A call that states both names is refused
    rather than resolved, because either choice would silently ignore something the caller said.
    """
    renamed: dict[str, object] = {}
    for name, value in arguments.items():
        current = RETIRED_ARGUMENT_NAMES.get(name)
        if current is None or name in accepted or current not in accepted:
            renamed[name] = value
            continue
        if current in arguments:
            raise ConflictingArgumentNames(
                f"{tool_name} was given both {name!r} and {current!r}; {name!r} is the older name of "
                f"{current!r} — pass {current!r} alone"
            )
        logger.info("Tool %r called with the retired argument %r; mapped to %r", tool_name, name, current)
        renamed[current] = value
    return renamed


def still_accepted(retired: str) -> str:
    """The sentence a tool's description says about a retired name it still answers to."""
    return f"{retired} is still accepted as the older name of {RETIRED_ARGUMENT_NAMES[retired]}, for one release. "
