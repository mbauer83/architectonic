"""How far into the assurance store a principal reads: its clearance, and the one ceiling every read uses.

**Clearance is a policy answer.** A principal is cleared to the highest level of the TLP order at which the
policies let it read the store — asked of the engine once per level, most sensitive first. It is held by
role assignment like any other access (`default_policies`: the clearance roles), so no second mechanism says
who is cleared for what. A token that was not made for the assurance store carries no clearance, whatever
its user holds.

**The ceiling is the lowest of three.** What a read shows is bounded by the deployment's own
`max_classification`, by the principal's clearance and, where accounts are served over plain HTTP, by the
transport's cap. It is worked out once per unit of work, where the exposure policy is built, and nowhere
else.

**An item is read where its engagement is read** (7.5). Analyses, nodes and edges carry the engagement they
were made in. Beside the ceiling, the reach holds the served engagements the principal reads something of;
an item of any other engagement — one not served, or detached — is withheld, as one above the ceiling is.
An item made before engagements were recorded is given the engagement served when the store opens, where
exactly one is (`assurance.engagement_assignment`). Only what that step cannot reach is read by the rule
below: an item made with no engagement since the store opened — by work no request addressed, such as a
command-line tool — counts as the engagement served where exactly one is; otherwise it is read only by a
principal who reads every engagement served, until a system administrator assigns it.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass

from src.application.access.authorization import (
    AccessRequest,
    Authorizer,
    Decision,
    Denied,
    PrincipalDirectory,
    reaches_assurance,
)
from src.application.assurance.engagement_assignment import sole_engagement
from src.application.operations.entry import Operation
from src.domain.assurance.classification import TLP_ORDER, ceiling_rank
from src.domain.identity.principal import Principal
from src.domain.operation_resource import AssuranceResource, ResourceReference

#: What a principal who holds no clearance is told when the store's operations are refused them.
NO_CLEARANCE = (
    "The assurance store is read with a clearance, and you hold none. A clearance is a role on the deployment,"
    " given like any other."
)

#: What the store serves over plain HTTP unless a system administrator stated otherwise (C10, SC16).
HTTP_DEFAULT_CAP = "TLP:GREEN"


def clearance_of(
    principal: Principal, *, directory: PrincipalDirectory, authorizer: Authorizer, engagement: str | None,
) -> str | None:
    """The most sensitive level `principal` may read the store at; None where it may read none."""
    if principal.token is not None and not principal.token.scope.assurance:
        return None
    facts = directory.facts_of(principal)
    for level in reversed(TLP_ORDER):
        answer = authorizer.answer(
            AccessRequest(
                principal.id, facts, "read", "read", lambda level=level: AssuranceResource(tlp=level), engagement,
            )
        )
        if answer.permitted and not answer.errors:
            return level
    return None


def naming_a_missing_clearance(
    decision: Decision, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference], *,
    directory: PrincipalDirectory, authorizer: Authorizer, engagement: str | None,
) -> Decision:
    """`decision`, or — where the policy refused a read or a write of the assurance store to a principal who
    holds no clearance — the same refusal saying that a clearance is what is missing. A refusal to a principal
    who is cleared stays as it was, and so does one of the store's administration, which no clearance gives:
    what is lacking there is some other role."""
    match decision:
        case Denied(reason="not_permitted", determining=determining) if (
            operation.action != "administer" and reaches_assurance(operation, resource)
            and clearance_of(principal, directory=directory, authorizer=authorizer, engagement=engagement) is None
        ):
            return Denied("no_clearance", NO_CLEARANCE, determining)
        case _:
            return decision


@dataclass(frozen=True, slots=True)
class AssuranceReach:
    """What one unit of work may do in the assurance store.

    `ceiling` bounds every read; `clearance` bounds every write, which no deployment setting or transport
    narrows — a writer is held to what they are cleared for, not to what this connection may show them.
    None in either is nothing at all.

    `engagements` are the engagements whose items are read, and None is every item whatever its
    engagement: the local user's and the system's own work. `everywhere` says the principal reads every
    engagement served, which is what reads an item no engagement was recorded for; `unassigned_as` is the
    engagement such an item counts as, where exactly one is served. `engagement` is where an item made in
    this unit of work is recorded: the engagement the request addressed.
    """

    ceiling: str | None
    clearance: str | None
    engagement: str | None = None
    engagements: frozenset[str] | None = None
    everywhere: bool = True
    unassigned_as: str | None = None

    def engagement_of(self, recorded: object) -> str | None:
        """The engagement an item recorded under `recorded` belongs to here: its own, else the one served."""
        return str(recorded) if recorded else self.unassigned_as

    def reads(self, recorded: object) -> bool:
        """Whether an item recorded under the engagement `recorded` (None: none recorded) is read here."""
        if self.engagements is None:
            return True
        engagement = self.engagement_of(recorded)
        return self.everywhere if engagement is None else engagement in self.engagements


def lowest(*levels: str | None) -> str | None:
    """The least of `levels` as ceilings; None — no clearance at all — is below every level."""
    if any(level is None for level in levels):
        return None
    return min((level for level in levels if level is not None), key=ceiling_rank)


@dataclass(frozen=True, slots=True)
class EngagementReach:
    """Where a principal reads and writes in the store, by engagement (`AssuranceReach`)."""

    #: The engagement the request addressed: where what it makes is recorded.
    engagement: str | None
    #: The served engagements the principal reads something of; None: every item, whatever its engagement.
    readable: frozenset[str] | None
    #: Every engagement served, in the order served.
    served: tuple[str, ...]

    @classmethod
    def unrestricted(cls, engagement: str | None) -> EngagementReach:
        """Every item, whatever its engagement: the local user's and the system's own work. An item with no
        engagement counts as the one addressed, so it can be joined to what is made there."""
        return cls(engagement, None, (engagement,) if engagement is not None else ())


def reach(
    *, deployment_ceiling: str, clearance: str | None, transport_cap: str | None,
    engagements: EngagementReach | None = None,
) -> AssuranceReach:
    """The reach of a principal with `clearance`, on a deployment that serves up to `deployment_ceiling`
    over a transport capped at `transport_cap` (None: not capped), reading the engagements `engagements`
    says (None: every item)."""
    caps = (deployment_ceiling, clearance) if transport_cap is None else (deployment_ceiling, clearance, transport_cap)
    where = engagements if engagements is not None else EngagementReach.unrestricted(None)
    return AssuranceReach(
        ceiling=lowest(*caps), clearance=clearance, engagement=where.engagement, engagements=where.readable,
        everywhere=where.readable is None or set(where.served) <= where.readable,
        unassigned_as=sole_engagement(where.served),
    )
