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
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.access.authorization import AccessRequest, Authorizer, PrincipalDirectory
from src.domain.assurance.classification import TLP_ORDER, ceiling_rank
from src.domain.identity.principal import Principal
from src.domain.operation_resource import AssuranceResource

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


@dataclass(frozen=True, slots=True)
class AssuranceReach:
    """What one unit of work may do in the assurance store.

    `ceiling` bounds every read; `clearance` bounds every write, which no deployment setting or transport
    narrows — a writer is held to what they are cleared for, not to what this connection may show them.
    None in either is nothing at all.
    """

    ceiling: str | None
    clearance: str | None


def lowest(*levels: str | None) -> str | None:
    """The least of `levels` as ceilings; None — no clearance at all — is below every level."""
    if any(level is None for level in levels):
        return None
    return min((level for level in levels if level is not None), key=ceiling_rank)


def reach(*, deployment_ceiling: str, clearance: str | None, transport_cap: str | None) -> AssuranceReach:
    """The reach of a principal with `clearance`, on a deployment that serves up to `deployment_ceiling`
    over a transport capped at `transport_cap` (None: not capped)."""
    caps = (deployment_ceiling, clearance) if transport_cap is None else (deployment_ceiling, clearance, transport_cap)
    return AssuranceReach(ceiling=lowest(*caps), clearance=clearance)
