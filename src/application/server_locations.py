"""How text that may name a place on the server's disk is told to a caller: with no such place in it.

The one owner of that (row 9.1: a non-administrator sees no absolute path; owner decision 2026-11-30: no
answer, refusal or message about engagements names a location on the server's disk). Text a tool printed or
a process wrote — git's words, a refusal's reason, an event's message — can quote where the deployment keeps
a repository, or any other file. `without_locations` replaces each location the caller names by what it is
(the repository's tier, "the engagement's folder"), so a path inside it stays readable relative to it, and
every other absolute path by `ELSEWHERE`.

What counts as an absolute path is spelled once, here: a POSIX path from the root (`/srv/x`), a `file://`
URL, a home-relative path (`~/x`) and a Windows drive path (`C:\\x`). A URL's path is not one: `/x` in
`https://host/x` follows a host, not the start of a word.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from pathlib import Path

#: What an absolute path no named location holds is replaced by.
ELSEWHERE = "[a location on the server]"

_PATH_CHARS = r"[^\s'\"`<>|]"
_LAST_CHAR = r"[^\s'\"`<>|.,;:!?)\]}]"
_ABSOLUTE = re.compile(
    rf"(?<![\w.~:/\\-])(?:(?:file://|~)?/{_PATH_CHARS}*{_LAST_CHAR}|[A-Za-z]:\\{_PATH_CHARS}*{_LAST_CHAR})"
)


def _spellings(location: Path) -> set[str]:
    """`location` as it may have been written into the text: as given, and resolved."""
    return {str(location), str(location.resolve())}


def without_locations(text: str, named: Mapping[Path, str], *, elsewhere: str = ELSEWHERE) -> str:
    """`text` with every location of `named` replaced by what it is, and every other absolute path by
    `elsewhere`. The longest location first, so a repository inside another is named as itself."""
    labels = {spelled: label for location, label in named.items() for spelled in _spellings(location)}
    for spelled in sorted(labels, key=len, reverse=True):
        text = text.replace(spelled, labels[spelled])
    return _ABSOLUTE.sub(elsewhere, text)
