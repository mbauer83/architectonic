"""An operation is a policy action independent of how the caller reached it."""

from dataclasses import dataclass
from typing import Literal

from src.application.operations.resolvers import Resolver

ActionGroup = Literal["read", "write", "administer"]


@dataclass(frozen=True, slots=True)
class Operation:
    operation_id: str
    action: ActionGroup
    resolve: Resolver
    tool_name: str | None = None
    #: Deletes what no version history can restore (the assurance store is not versioned), so a personal
    #: access token needs its `destructive` opt-in to perform it.
    irreversible: bool = False
    #: Performed only from a browser session, whatever the action group: making a credential with a
    #: credential would let a leaked token renew or widen itself.
    session_only: bool = False
    #: Acts only on the caller's own session, password or tokens, so anyone admitted may perform it: no
    #: role is needed to log out. What it may touch is the operation's own to hold to.
    self_service: bool = False
    #: Open to a session whose account still has a password somebody else chose. Such a session replaces
    #: the password or logs out; everything else waits until it has.
    before_password_change: bool = False

    def __post_init__(self) -> None:
        if not callable(self.resolve):
            raise ValueError(f"{self.operation_id} has no resource resolver")
        if self.action not in ("read", "write", "administer"):
            raise ValueError(f"{self.operation_id} has invalid action group {self.action!r}")


def named_tool(
    operation_id: str, action: ActionGroup, resolve: Resolver, *, irreversible: bool = False,
) -> Operation:
    """An MCP tool published under the operation's own name."""
    return Operation(operation_id, action, resolve, operation_id, irreversible)
