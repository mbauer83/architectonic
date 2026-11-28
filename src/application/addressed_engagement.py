"""Which engagement the current unit of work is about, by name.

Bound where the acting principal is bound and for the same duration: by the layer that reads a request's
address, and by the write queue's worker from the job it is about to run — a job carries the engagement
it was submitted for as it carries who submitted it, and never runs for whichever the worker served last.

Only the name lives here. What is served under a name, and what a name means where none is bound, is the
serving layer's (`infrastructure.rest.routers._served`).
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

_addressed: ContextVar[str | None] = ContextVar("addressed_engagement", default=None)


@contextmanager
def addressing(name: str | None) -> Iterator[None]:
    """The unit of work inside is about the engagement called `name`; about none in particular for None."""
    token = _addressed.set(name)
    try:
        yield
    finally:
        _addressed.reset(token)


def addressed_engagement() -> str | None:
    """The name the current unit of work was bound to, whether or not anything is served under it."""
    return _addressed.get()
