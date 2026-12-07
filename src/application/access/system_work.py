"""Work the server starts itself, acting as `SYSTEM`.

Start-up, the filesystem watcher, the index refresh that follows it, and the poll that pulls a remote are
started by nobody's request. Each says so where it starts, with `as_the_system()`: it acts as `SYSTEM` and
reads and changes the whole repository, as the server's own work does. What it records names `system` —
an identity journal entry, a recorded policy activation — rather than nobody, or the local user a
single-user process would otherwise fall back to.

Bound at the entry point and nowhere deeper, so an entry point that forgot is visible where it starts, and
`tests/architecture/test_background_work_runs_as_the_system.py` holds every one of them to it.

Usable as a context manager, and as a decorator on a synchronous function that a thread runs. A coroutine
says `with as_the_system():` in its body: decorating it would bind the principal only while the coroutine
object is created.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager

from src.application.access.acting import acting_as
from src.application.artifacts.visibility import UNRESTRICTED, reading_with, writing_with
from src.domain.identity.principal import SYSTEM


@contextmanager
def as_the_system() -> Iterator[None]:
    """Work inside acts as `SYSTEM`, and reads and may change everything."""
    with acting_as(SYSTEM), reading_with(lambda: UNRESTRICTED), writing_with(lambda: UNRESTRICTED):
        yield
