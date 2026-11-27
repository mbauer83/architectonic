"""The principal the current unit of work acts as.

Bound in exactly three places, each from something it was handed:

* the authentication layer binds the principal it resolved for a request, for that request;
* the MCP layer binds the principal of each message from that message's own HTTP request, because a
  long-lived MCP session handles messages in a task the first request started;
* the write queue's worker binds the actor carried by the job it is about to run.

It is never read on one side of a queue to mean something on the other: a job records its actor as a field
when it is submitted, and the worker binds that field.

A process that serves accounts (`auth.mode: required`) has no principal until one is bound, and asking for
one fails. A single-user process acts as the local owner whenever nothing else is bound, which is what a
command-line tool, a test and an `auth.mode: none` backend are.
"""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from src.domain.identity.principal import LOCAL_OWNER, Principal

_bound: ContextVar[Principal | None] = ContextVar("acting_principal", default=None)
_when_unbound: Principal | None = LOCAL_OWNER


class NoActingPrincipal(RuntimeError):
    """Work was started for nobody, in a process where every unit of work has someone it acts as."""


def serve_accounts_only() -> None:
    """From now on this process acts as nobody unless a principal is bound."""
    global _when_unbound
    _when_unbound = None


def serve_the_local_owner() -> None:
    """From now on this process acts as the local owner where no principal is bound (the default)."""
    global _when_unbound
    _when_unbound = LOCAL_OWNER


@contextmanager
def acting_as(principal: Principal) -> Iterator[None]:
    token = _bound.set(principal)
    try:
        yield
    finally:
        _bound.reset(token)


def acting_principal() -> Principal:
    principal = _bound.get() or _when_unbound
    if principal is None:
        raise NoActingPrincipal("No principal is bound to this unit of work.")
    return principal
