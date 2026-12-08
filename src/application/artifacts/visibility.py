"""What a reader of the repository may see: stated wherever the repository is read, never assumed.

Every `ArtifactRepository` is constructed with a `VisibilityScope`, so there is no read that was made
without deciding whose eyes it is for. A request's repository carries the scope of its principal; code
that reads for the system itself — verification, the write path, index maintenance — says
`scope=UNRESTRICTED` in so many words, and each such place is one search away.

A scope names content the way the index stores it: by tier, kind and group. Which groups a principal
reaches follows from the scope mask and from which space each group is in; that translation is the access
layer's. This module only carries the answer to where the rows are selected.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Final, Literal

Tier = Literal["engagement", "enterprise"]

@dataclass(frozen=True, slots=True)
class Readable:
    """One kind of content in one tier: all of it, or the groups named."""

    tier: Tier
    kind: str
    #: None: every group of the kind in the tier. Otherwise exactly these group names, as the index
    #: stores them — content filed in no group is in the group `uncategorized`.
    groups: frozenset[str] | None = None
    #: Types of the kind withheld here although the rest of it is admitted: an entity of one of them is
    #: not admitted. Where a row's type is not known it is not admitted either, while any is withheld.
    types_withheld: frozenset[str] = frozenset()
    #: Groups of the kind withheld here although `groups` admits them: what a space whose own cell is decided
    #: otherwise holds of a tier read whole. Its content is admitted, where it is, by that space's own entry.
    groups_withheld: frozenset[str] = frozenset()

    def admits_group(self, group: str) -> bool:
        return (self.groups is None or group in self.groups) and group not in self.groups_withheld

    def admits_type(self, artifact_type: str | None) -> bool:
        if not self.types_withheld:
            return True
        return artifact_type is not None and artifact_type not in self.types_withheld


@dataclass(frozen=True, slots=True)
class VisibilityScope:
    """The content a reader may see. `readable` None is everything."""

    readable: tuple[Readable, ...] | None

    @classmethod
    def of(cls, readable: Iterable[Readable]) -> VisibilityScope:
        return cls(tuple(readable))

    @property
    def is_unrestricted(self) -> bool:
        return self.readable is None

    def admits(self, tier: str, kind: str, group: str, artifact_type: str | None = None) -> bool:
        """Whether content of `kind` in `group` of `tier` — of `artifact_type`, where it is known — is within
        the scope."""
        if self.readable is None:
            return True
        return any(
            entry.tier == tier and entry.kind == kind and entry.admits_group(group) and entry.admits_type(artifact_type)
            for entry in self.readable
        )

    def writes_some(self, tier: str, kind: str) -> bool:
        """Whether any content of `kind` in `tier` is within the scope, in whichever group."""
        if self.readable is None:
            return True
        return any(entry.tier == tier and entry.kind == kind for entry in self.readable)


#: Everything, for the system's own reads. Said where it is meant; it is never a default.
UNRESTRICTED: Final = VisibilityScope(None)

#: A scope that admits nothing: what a request made by nobody reads with.
NOTHING: Final = VisibilityScope(())


class _Reader:
    """The scope of the current unit of work, worked out when a read first asks and kept for its rest."""

    def __init__(self, scope_of: Callable[[], VisibilityScope]) -> None:
        self._scope_of = scope_of
        self._scope: VisibilityScope | None = None

    def scope(self) -> VisibilityScope:
        if self._scope is None:
            self._scope = self._scope_of()
        return self._scope


_reader: ContextVar[_Reader | None] = ContextVar("reader_scope", default=None)
_writer: ContextVar[_Reader | None] = ContextVar("writer_scope", default=None)


@contextmanager
def reading_with(scope_of: Callable[[], VisibilityScope]) -> Iterator[None]:
    """Reads made inside are made with the scope `scope_of` answers.

    Bound beside the acting principal, by the same layers and for the same duration. It is asked at most
    once, and only if something reads: most requests read no repository content.
    """
    token = _reader.set(_Reader(scope_of))
    try:
        yield
    finally:
        _reader.reset(token)


def reader_scope() -> VisibilityScope:
    """The scope the current unit of work reads with. Work nobody bound a reader for is the system's own —
    startup, reconciliation, a command-line tool — and reads everything."""
    reader = _reader.get()
    return reader.scope() if reader is not None else UNRESTRICTED


@contextmanager
def writing_with(scope_of: Callable[[], VisibilityScope]) -> Iterator[None]:
    """Writes made inside may change the content `scope_of` answers, and no other.

    Bound where the reader's scope is. A write is queued and runs on another thread: the queue carries
    both scopes with the job, as it carries who the job acts for, and binds them again around it.
    """
    token = _writer.set(_Reader(scope_of))
    try:
        yield
    finally:
        _writer.reset(token)


def writer_scope() -> VisibilityScope:
    """The content the current unit of work may change; everything where nobody bound a writer."""
    writer = _writer.get()
    return writer.scope() if writer is not None else UNRESTRICTED


def bound_scopes() -> tuple[Callable[[], VisibilityScope], Callable[[], VisibilityScope]]:
    """The reader's and the writer's scope as this unit of work has them bound now, to bind again inside it.

    Not `reader_scope` and `writer_scope` themselves: bound as a scope, each reads the variable the binding
    has just replaced with itself, and asking it recursed until the stack ran out — every in-process MCP
    read of repository content crashed. What is bound outside is taken before the new binding is made.
    """
    reader, writer = _reader.get(), _writer.get()
    return (
        reader.scope if reader is not None else (lambda: UNRESTRICTED),
        writer.scope if writer is not None else (lambda: UNRESTRICTED),
    )
