"""The principal the current unit of work acts as.

Bound in exactly four places, each from something it was handed:

* the authentication layer binds the principal it resolved for a request, for that request;
* the MCP layer binds the principal of each message from that message's own HTTP request, because a
  long-lived MCP session handles messages in a task the first request started;
* a queue's worker binds the principal carried by the job it is about to run (`carried_by`);
* work the server starts itself binds `SYSTEM` where it starts (`system_work.as_the_system`).

It is never read on one side of a queue to mean something on the other: a job is given its principal when
it is submitted, `carried_by` refuses one without, and the worker binds what the job carries. This module is
the one place that says what a job runs as.

A process that serves accounts (`auth.mode: required`) has no principal until one is bound, and asking for
one fails. A single-user process acts as the local user whenever nothing else is bound, which is what a
command-line tool, a test and an `auth.mode: none` backend are.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import TypeVar

from src.domain.identity.principal import LOCAL_USER, Principal

_T = TypeVar("_T")


@dataclass(frozen=True, slots=True)
class CommitAttribution:
    """How a change this principal asked for is attributed in version history.

    Resolved from the identity store when a write is submitted and carried by the job, so the name and
    address are read once, for the commit, and are held nowhere else.
    """

    author_name: str
    author_email: str
    #: Who asked, as the trailer states it: the login, and the token's name where a token carried the request.
    requested_by: str
    #: The account alone, as a commit names whose work it carries: the login, whatever carried the request.
    account: str


@dataclass(frozen=True, slots=True)
class _Acting:
    principal: Principal
    attribution: CommitAttribution | None


_bound: ContextVar[_Acting | None] = ContextVar("acting_principal", default=None)
_when_unbound: Principal | None = LOCAL_USER


class NoActingPrincipal(RuntimeError):
    """Work was started for nobody, in a process where every unit of work has someone it acts as."""


class JobWithoutPrincipal(TypeError):
    """A job was submitted to a queue without the principal it runs as: a defect at the submitting call."""


def serve_accounts_only() -> None:
    """From now on this process acts as nobody unless a principal is bound."""
    global _when_unbound
    _when_unbound = None


def serve_the_local_owner() -> None:
    """From now on this process acts as the local user where no principal is bound (the default)."""
    global _when_unbound
    _when_unbound = LOCAL_USER


@contextmanager
def acting_as(principal: Principal, attribution: CommitAttribution | None = None) -> Iterator[None]:
    token = _bound.set(_Acting(principal, attribution))
    try:
        yield
    finally:
        _bound.reset(token)


def acting_principal() -> Principal:
    bound = _bound.get()
    principal = bound.principal if bound is not None else _when_unbound
    if principal is None:
        raise NoActingPrincipal("No principal is bound to this unit of work.")
    return principal


def acting_attribution() -> CommitAttribution | None:
    """How a commit made now is attributed; None where the service identity is the author."""
    bound = _bound.get()
    return bound.attribution if bound is not None else None


def carried_by(principal: Principal, job: Callable[[], _T]) -> Callable[[], _T]:
    """`job`, to run as `principal` on whichever thread takes it up.

    Called where a job is submitted, so a job for nobody is refused there — at the call that forgot, not
    later on a worker where nobody is waiting to be told. The worker binds the principal around the job and
    unbinds it after, so a job never runs as whoever the worker served last.
    """
    if not isinstance(principal, Principal):
        raise JobWithoutPrincipal(f"A job is submitted with the principal it runs as, not {principal!r}.")

    def as_its_principal() -> _T:
        with acting_as(principal):
            return job()

    return as_its_principal
