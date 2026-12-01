"""The assurance reach of the current unit of work: bound once, worked out when first asked.

Bound beside the acting principal and its repository scopes, by the same layers and for the same duration
(`artifacts.visibility`): the authentication layer for a request, the MCP layer for each message. Asked at
most once per unit of work, and only if something reads or writes the assurance store — most requests do
neither.

Work nobody bound a reach for is the system's own (start-up, a command-line tool, an in-process server): it
reads with the deployment's own ceiling and writes anything.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator
from contextlib import contextmanager
from contextvars import ContextVar

from src.application.access.clearance import AssuranceReach
from src.domain.assurance.classification import TLP_ORDER

#: The clearance of work nobody bound a reach for: the system's own, which writes anything.
SYSTEM_CLEARANCE = TLP_ORDER[-1]


class _Reach:
    def __init__(self, reach_of: Callable[[], AssuranceReach]) -> None:
        self._reach_of = reach_of
        self._reach: AssuranceReach | None = None

    def reach(self) -> AssuranceReach:
        if self._reach is None:
            self._reach = self._reach_of()
        return self._reach


_bound: ContextVar[_Reach | None] = ContextVar("assurance_reach", default=None)

#: What a request made by nobody reaches: nothing.
NO_REACH = AssuranceReach(ceiling=None, clearance=None)


@contextmanager
def reaching_with(reach_of: Callable[[], AssuranceReach]) -> Iterator[None]:
    """Assurance reads and writes made inside are held to the reach `reach_of` answers."""
    token = _bound.set(_Reach(reach_of))
    try:
        yield
    finally:
        _bound.reset(token)


def bound_reach() -> AssuranceReach | None:
    """The reach bound for this unit of work; None where nobody bound one."""
    bound = _bound.get()
    return bound.reach() if bound is not None else None


def is_cleared() -> bool:
    """Whether the current unit of work is cleared to read anything of the store; the system's own work is."""
    bound = bound_reach()
    return bound is None or bound.clearance is not None


def current_reach(deployment_ceiling: str) -> AssuranceReach:
    """The reach of the current unit of work: what was bound for its principal — which already includes the
    deployment's ceiling — or, for the system's own work, `deployment_ceiling`, writing anything."""
    bound = bound_reach()
    return bound if bound is not None else AssuranceReach(deployment_ceiling, SYSTEM_CLEARANCE)
