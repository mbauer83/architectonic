"""Why a principal may or may not read or write a cell: the mask's answer for that cell, made readable.

The grid a page draws is the scope mask, so a cell is explained by the very evaluation the mask made of
it — the engine asked about that cell and that action, under the credential's ceiling — and not by a
second decision that could disagree with it. What the engine answers is a list of policy ids, and a
role a principal holds is a template link named by the grant it is (`Grant.link_id`). Readable means
the two told apart: the grants that decided are given back as grants, matched against the principal's
own by that name, and the rest are the policies that decided by their `@id`.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.access.authorization import PrincipalFacts
from src.application.access.grants import Grant
from src.application.access.scope_mask import Cell, GridAuthorizer, MaskAction, within_the_credential
from src.domain.identity.grant_scope import GrantScope
from src.domain.identity.principal import Principal

#: Why a cell is refused, where it is.
NOT_PERMITTED = "not_permitted"
POLICY_ERROR = "policy_error"
BEYOND_THE_CREDENTIAL = "token_scope"


@dataclass(frozen=True, slots=True)
class CellDecision:
    """One action on one cell, and what decided it."""

    action: MaskAction
    permitted: bool
    #: Why it is refused; None where it is permitted.
    reason: str | None
    #: The policies that decided, by their id — those that failed to evaluate, where one did.
    policies: tuple[str, ...]
    #: The principal's grants that decided.
    grants: tuple[Grant, ...]


def _refusal(permitted: bool, errors: tuple[str, ...], within: bool) -> str | None:
    if errors:
        return POLICY_ERROR
    if not permitted:
        return NOT_PERMITTED
    return None if within else BEYOND_THE_CREDENTIAL


def decided_cell(
    principal: Principal, facts: PrincipalFacts, cell: Cell, action: MaskAction, *,
    authorizer: GridAuthorizer, engagement: str | None,
) -> CellDecision:
    """The mask's answer for `action` on `cell`, with what decided it."""
    answer = authorizer.answer_cells(principal.id, facts, (cell,))[(cell, action)]
    links = {grant.link_id: grant for grant in facts.grants}
    reason = _refusal(answer.permitted, answer.errors, within_the_credential(principal, action, engagement, cell))
    return CellDecision(
        action=action, permitted=reason is None, reason=reason,
        policies=answer.errors or tuple(policy for policy in answer.determining if policy not in links),
        grants=tuple(links[policy] for policy in answer.determining if policy in links),
    )


def grants_about(facts: PrincipalFacts, place: GrantScope) -> tuple[Grant, ...]:
    """The principal's grants that reach into `place`: on it, on what holds it, or on a part of it."""
    return tuple(grant for grant in facts.grants if place.within(grant.scope) or grant.scope.within(place))
