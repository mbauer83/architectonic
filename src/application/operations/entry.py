"""An operation is a policy action independent of how the caller reached it."""

from dataclasses import dataclass, field
from typing import Literal

from src.application.operations.resolvers import Resolver

ActionGroup = Literal["read", "write", "administer"]

#: What one call of an operation costs the server. `heavy` is a derivation over the model or the store — a
#: graph traversal, a viewpoint, a render, a whole-store check, a bulk write — and is what the request limits
#: hold to fewer at once and fewer a minute (`limits:`); `light` is everything else. Declared on every
#: operation, whichever surface carries it, so an MCP-only operation is not light by omission.
Cost = Literal["light", "heavy"]


@dataclass(frozen=True, slots=True)
class Operation:
    operation_id: str
    action: ActionGroup
    resolve: Resolver
    tool_name: str | None = None
    #: What a call costs (`Cost`). Stated on every operation: there is no default to inherit.
    cost: Cost = field(kw_only=True)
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
    #: Kept in the decision log by name whenever it is allowed, as a write is, though it only reads: what it
    #: answers leaves every control the product has (a portable file), so who made each one must be on record.
    #: Allowed reads are otherwise counted, not listed.
    recorded: bool = False

    def __post_init__(self) -> None:
        if not callable(self.resolve):
            raise ValueError(f"{self.operation_id} has no resource resolver")
        if self.action not in ("read", "write", "administer"):
            raise ValueError(f"{self.operation_id} has invalid action group {self.action!r}")
        if self.cost not in ("light", "heavy"):
            raise ValueError(f"{self.operation_id} has invalid cost {self.cost!r}")


def named_tool(
    operation_id: str, action: ActionGroup, resolve: Resolver, *, cost: Cost, irreversible: bool = False,
) -> Operation:
    """An MCP tool published under the operation's own name."""
    return Operation(operation_id, action, resolve, operation_id, irreversible, cost=cost)
