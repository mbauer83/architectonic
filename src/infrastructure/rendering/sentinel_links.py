"""The sentinel link a rendered line carries to name what it draws — written onto a line, and read back off one.

``[[arch://id label]]`` makes *label* the anchor of a link to ``arch://id``; ``[[arch://id]]`` is the same link as a
clause of its own. PlantUML renders either as an ``<a href="arch://id">``, which the viewer resolves back to what
the line stands for: an activity step or lane (`src.diagram_types.activity._step_links`), or the stored diagram a
sequence reference points at (`src.diagram_types.sequence._annotations`).

Both directions live here because they are one syntax, whichever notation writes it. A second reading of it is a
defect, and `tests/architecture/test_each_syntax_has_one_reader.py` carries the row that says so.
"""

from __future__ import annotations

_SCHEME = "arch://"
_START = f"[[{_SCHEME}"


def _escaped(text: str) -> str:
    """*text* safe inside a link: `]` would close it early, so it is percent-escaped (and unescaped on reading)."""
    return text.replace("]", "%5D")


def sentinel_link(target: str, label: str) -> str:
    """*label* as the anchor of a link to *target* — ``[[arch://target label]]``."""
    return f"[[{_SCHEME}{_escaped(target)} {_escaped(label)}]]"


def link_clause(url: str) -> str:
    """A link to *url* as a clause of its own — ``[[url]]``."""
    return f"[[{_escaped(url)}]]"


def sentinel_clause(target: str) -> str:
    """The sentinel for *target* as a clause of its own — ``[[arch://target]]``."""
    return link_clause(f"{_SCHEME}{target}")


def sentinel_of(line: str) -> str | None:
    """What a rendered line stands for, or None where the line carries no sentinel.

    One reading serves both forms. `sentinel_link` puts the label after the target, so the target ends at the space
    before it; `sentinel_clause` closes the link straight after it, so it ends at the closing bracket. Whichever comes
    first is the end of the target, and `]` inside it was escaped on the way out.
    """
    at = line.find(_START)
    if at < 0:
        return None
    rest = line[at + len(_START):]
    ends = [where for where in (rest.find(" "), rest.find("]")) if where >= 0]
    target = rest[:min(ends)] if ends else rest
    return target.replace("%5D", "]") or None


def sentinel_target(href: str) -> str | None:
    """What a rendered anchor's ``href`` names, or None where it is not a sentinel — the drawn form of the link,
    ``arch://id``, as PlantUML writes it onto ``<a>``."""
    if not href.startswith(_SCHEME):
        return None
    return href[len(_SCHEME):].replace("%5D", "]") or None
