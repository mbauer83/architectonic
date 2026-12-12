"""No answer of a walked surface names a place on the machine that serves it.

An answer is read by someone else's machine — a browser, an agent over MCP, a log an operator pastes
into a ticket. A path below the server's home or its temporary directory tells that reader where the
deployment lives and nothing it can use: it cannot open the file, and the repository-relative path is
the address every surface already speaks (`repository_path`). The first of these to be noticed was a
deletion relaying "Rendered PNG: /home/…/diagram-catalog/rendered/x.png" as a warning.

One question, asked by every walk of every answer it receives, rather than a test per message: the
class is "any text built from a `Path`", and nobody can list its members ahead of time.

`LOCAL_PATH_ANSWERS` holds the operations whose answer names such a place on purpose. It only shrinks.
"""

from __future__ import annotations

import tempfile
from pathlib import Path

from tools.quality.fixture_workspace import FixtureWorkspace

_CHECKOUT = Path(__file__).resolve().parents[2]

#: Operation or tool -> why its answer names a place on the serving machine. Shrink-only: an entry is
#: a decision someone made about one answer, and a new one needs the same.
LOCAL_PATH_ANSWERS: dict[str, str] = {
    "assurance_store_status": (
        "`db_path` is told on purpose, to the single local user of a backend without accounts and to nobody "
        "under accounts (`store_location_for_caller`, row 9.1): that user runs the machine and is told which "
        "file to back up. Found when the MCP read walk first asked the question; the walks run without accounts."
    ),
}


def serving_machine_roots(workspace: FixtureWorkspace | None = None) -> tuple[str, ...]:
    """The places an answer has no business naming: the served content, the checkout, home, temp.

    Longest first, so the finding names the most specific root the answer gave away.
    """
    places = {str(Path.home()), str(_CHECKOUT), tempfile.gettempdir()}
    if workspace is not None:
        places |= {str(workspace.root), str(workspace.root.resolve())}
    return tuple(sorted(places, key=len, reverse=True))


def local_path_named_in(answer: str, roots: tuple[str, ...]) -> str | None:
    """The stretch of ``answer`` that names a place under one of ``roots``, or ``None``.

    The stretch rather than a yes: a failure that says only "names a local path" sends its reader to
    a megabyte of answer to find it.
    """
    for root in roots:
        at = answer.find(root)
        if at >= 0:
            return answer[max(0, at - 60) : at + len(root) + 100]
    return None


def finding(operation: str, answer: str, roots: tuple[str, ...]) -> str | None:
    """A walk failure for ``operation`` where its answer names a local place and is not registered."""
    if operation in LOCAL_PATH_ANSWERS:
        return None
    named = local_path_named_in(answer, roots)
    if named is None:
        return None
    return f"{operation}: the answer names a place on the serving machine: …{named}…"
