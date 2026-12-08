"""The decision log: who was allowed or refused what, kept for as long as the deployment states.

Writes, administration, every refusal and every read whose answer leaves the product (`Operation.recorded`)
are recorded one by one: who, which operation, on what, allowed or denied, the policies that determined it,
and the token that carried the request if one did. Other allowed reads are counted, not listed — per
principal, per resource cell, per day — so the log says how much was read of what without becoming a
record of everything each person looked at, and stays bounded by principals × cells × days whatever the
request volume.

It names principals by their opaque ids. It is personal data all the same, readable by system administrators only.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from src.application.access import policy_model as m
from src.application.access.authorization import Decision, Denied
from src.application.operations.entry import Operation
from src.domain.identity.principal import Principal
from src.domain.operation_resource import ResourceReference
from src.domain.paging import Page

_DAY = 86400


@dataclass(frozen=True, slots=True)
class RecordedDecision:
    at: int
    principal_id: str
    #: The token that carried the request; None for a session.
    token_id: str | None
    operation_id: str
    action: str
    #: The resource as the policy engine was asked about it, e.g. `Repository::"ENG-A"`.
    resource: str
    outcome: Literal["allow", "deny"]
    #: Why it was refused, as the client was told; None where it was allowed.
    reason: str | None
    #: The policies, grants or built-in rules that determined the outcome.
    determining: tuple[str, ...]
    #: How the log names this entry once it holds it; None for a decision not yet recorded. A file that leaves
    #: the product (a portable export) carries it, so the entry recording its making can be found.
    entry_id: str | None = None


@dataclass(frozen=True, slots=True)
class Decided:
    """A decision as it was made and kept: the id of its log entry where it was kept in full, else None."""

    decision: Decision
    entry_id: str | None


@dataclass(frozen=True, slots=True)
class ReadCount:
    day: int
    principal_id: str
    resource: str
    count: int


@dataclass(frozen=True, slots=True)
class DecisionFilter:
    """Which decisions of the log a reader asks for; nothing stated is everything."""

    principal_id: str | None = None
    outcome: Literal["allow", "deny"] | None = None
    operation_id: str | None = None
    #: Decisions about this engagement: the repository itself and what lies in it.
    engagement: str | None = None
    #: From this second on, and before that one.
    since: int | None = None
    until: int | None = None


class DecisionLog(Protocol):
    def record(self, decision: RecordedDecision) -> str:
        """Keep `decision`; the id the log names the entry by."""
        ...
    def count_read(self, *, day: int, principal_id: str, resource: str) -> None: ...
    def decisions(
        self, *, limit: int | None = None, cursor: str | None = None, only: DecisionFilter = DecisionFilter(),
    ) -> Page[RecordedDecision]: ...
    def read_counts(
        self, *, since_day: int, limit: int | None = None, cursor: str | None = None,
        principal_id: str | None = None,
    ) -> Page[ReadCount]:
        """From `since_day` on; only `principal_id`'s where one is named."""
        ...
    def drop_before(self, at: int) -> int: ...


def day_of(at: int) -> int:
    """The day `at` falls in, as the POSIX second it starts at (UTC)."""
    return at - at % _DAY


def named(reference: Callable[[], ResourceReference], engagement: str | None) -> str:
    """The resource of a decision in the engine's own spelling; the engagement where it cannot be resolved."""
    try:
        resource = m.resource_entities(reference(), engagement).resource
    except ValueError:
        resource = m.uid(m.REPOSITORY, engagement or "")
    return f'{resource["type"]}::"{resource["id"]}"'


def log_decision(
    log: DecisionLog,
    principal: Principal,
    operation: Operation,
    resource: Callable[[], ResourceReference],
    decision: Decision,
    *,
    engagement: str | None,
    now: int,
) -> str | None:
    """Record `decision`: in full unless it allowed a read, which is counted — a `recorded` read too is kept in full.

    The id of the entry kept in full; None where the read was only counted."""
    where = named(resource, engagement)
    if not isinstance(decision, Denied) and operation.action == "read" and not operation.recorded:
        log.count_read(day=day_of(now), principal_id=principal.id, resource=where)
        return None
    refused = decision if isinstance(decision, Denied) else None
    return log.record(RecordedDecision(
        at=now,
        principal_id=principal.id,
        token_id=principal.token.token_id if principal.token is not None else None,
        operation_id=operation.operation_id,
        action=operation.action,
        resource=where,
        outcome="deny" if refused else "allow",
        reason=refused.reason if refused else None,
        determining=decision.determining,
    ))
