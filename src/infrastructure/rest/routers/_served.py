"""The engagements this process serves, and the one the current unit of work is about.

A backend serves one engagement repository or several, over one enterprise repository. Which of them a
request means is stated by its address and bound here for its duration — by the layer that reads the
address, once — so that the many places that ask for "the repository" or "the engagement root" ask this
module and cannot answer for another engagement, or for whichever was served last.

With exactly one engagement served, work that binds none means that one: a single-user backend, a
command-line tool and every address without an engagement in it. With several, work that binds none
has no engagement, and is told so rather than handed one.

This is all the engagement-shaped state the REST layer has. `state.py` reads it and keeps none. The
binding itself is `application.addressed_engagement`, so that work below this layer — a queued write —
can carry it.
"""

from __future__ import annotations

import threading
from contextlib import AbstractContextManager
from dataclasses import dataclass
from pathlib import Path

from src.application.addressed_engagement import addressed_engagement, addressing
from src.application.artifacts.query import ArtifactRepository


@dataclass(frozen=True, slots=True)
class ServedEngagement:
    """One engagement repository as this process serves it."""

    name: str
    #: The repository as the system itself reads it; a request's reads go through its reader's scope.
    repo: ArtifactRepository
    root: Path
    #: The enterprise repository it is read over; None where the deployment mounts none.
    enterprise_root: Path | None = None
    #: Enterprise writes are permitted through the administration addresses.
    admin_mode: bool = False
    #: Every engagement write is refused.
    read_only: bool = False


_lock = threading.Lock()
_engagements: dict[str, ServedEngagement] = {}


def serve(engagement: ServedEngagement, *, beside_the_others: bool = False) -> None:
    """Serve `engagement` — as the only one, unless it is added beside those already served."""
    with _lock:
        if not beside_the_others:
            _engagements.clear()
        _engagements[engagement.name] = engagement


def withdraw(name: str) -> ServedEngagement | None:
    """Stop serving the engagement called `name`; the one withdrawn, or None where none was served."""
    with _lock:
        return _engagements.pop(name, None)


def serve_none() -> None:
    with _lock:
        _engagements.clear()


def served() -> tuple[ServedEngagement, ...]:
    """Every engagement served, in the order they were added."""
    with _lock:
        return tuple(_engagements.values())


def find(name: str) -> ServedEngagement | None:
    with _lock:
        return _engagements.get(name)


def serving(name: str) -> AbstractContextManager[None]:
    """The unit of work inside is about the engagement called `name`."""
    return addressing(name)


def bound_name() -> str | None:
    """The name the current unit of work was bound to, whether or not it is served."""
    return addressed_engagement()


def current() -> ServedEngagement | None:
    """The engagement the current unit of work is about, or None where there is none: nothing is
    served, the one bound is not served, or several are served and none was bound."""
    name = addressed_engagement()
    with _lock:
        if name is not None:
            return _engagements.get(name)
        return next(iter(_engagements.values())) if len(_engagements) == 1 else None
