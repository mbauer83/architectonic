"""How text that may name a place on the server's disk is told to a caller: with no such place in it.

The one owner of that (row 9.1: a non-administrator sees no absolute path; owner decision 2026-11-30: no
answer, refusal or message about engagements names a location on the server's disk). Text a tool printed or
a process wrote — git's words, a refusal's reason, an event's message — can quote where the deployment keeps
a repository, or any other file. `without_locations` replaces each location the caller names by what it is
(the repository's tier, "the engagement's folder"), or by nothing (`RELATIVE`) so that a path inside it reads
relative to it, as a verifier finding's does; and every other absolute path by `ELSEWHERE`.

What counts as an absolute path is spelled once, here: a POSIX path from the root (`/srv/x`), a `file://`
URL, a home-relative path (`~/x`) and a Windows drive path (`C:\\x`). A URL's path is not one: `/x` in
`https://host/x` follows a host, not the start of a word. Nor is an address the caller can reach: a refusal that
says where to go instead (`GET /api/candidates`) names a route, and the caller hands the prefixes its own routes
begin with as `addresses`, and a path segment after a placeholder (`/api/candidates/<id>/apply`) continues
the address before it rather than starting a path of its own.
"""

from __future__ import annotations

import re
from collections.abc import Callable, Mapping
from pathlib import Path

#: What an absolute path no named location holds is replaced by.
ELSEWHERE = "[a location on the server]"

#: Name a location by this to show a path inside it relative to it (`docs/a.md`), and the location itself as `.`.
RELATIVE = ""

_PATH_CHARS = r"[^\s'\"`<>|]"
_LAST_CHAR = r"[^\s'\"`<>|.,;:!?)\]}]"
_ABSOLUTE = re.compile(
    rf"(?<![\w.~:/\\>-])(?:(?:file://|~)?/{_PATH_CHARS}*{_LAST_CHAR}|[A-Za-z]:\\{_PATH_CHARS}*{_LAST_CHAR})"
)


def _spellings(location: Path) -> set[str]:
    """`location` as it may have been written into the text: as given, and resolved; without a trailing
    separator, which is the path's own and not the location's."""
    return {str(spelled).rstrip("/\\") or str(spelled) for spelled in (location, location.resolve())}


def _named(label: str) -> Callable[[re.Match[str]], str]:
    def replacement(found: re.Match[str]) -> str:
        separator = found.group("separator")
        if not separator:
            return label or "."
        return f"{label}{separator}" if label else ""
    return replacement


def _unless_an_address(addresses: tuple[str, ...], elsewhere: str) -> Callable[[re.Match[str]], str]:
    def replacement(found: re.Match[str]) -> str:
        return found.group(0) if found.group(0).startswith(addresses) else elsewhere
    return replacement


def without_locations(
    text: str, named: Mapping[Path, str], *, elsewhere: str = ELSEWHERE, addresses: tuple[str, ...] = (),
) -> str:
    """`text` with every location of `named` replaced by what it is, and every other absolute path by
    `elsewhere` — except one beginning with one of `addresses`, which is a route the caller can reach. The
    longest location first, so a repository inside another is named as itself; a location is matched only as a
    whole path component, so `/srv/eng` does not name `/srv/eng2`."""
    labels = {spelled: label for location, label in named.items() for spelled in _spellings(location)}
    for spelled in sorted(labels, key=len, reverse=True):
        location = re.compile(re.escape(spelled) + r"(?:(?P<separator>[/\\])|(?![\w.-]))")
        text = location.sub(_named(labels[spelled]), text)
    return _ABSOLUTE.sub(_unless_an_address(addresses, elsewhere), text)
