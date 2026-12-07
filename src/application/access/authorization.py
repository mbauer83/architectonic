"""Whether a principal may perform an operation: the one decision every route and every tool asks for.

The decision is a composition, in a fixed order, of things that answer different questions:

1. **The credential's ceiling.** A personal access token never administers, writes only if its scope says
   so, works only in the engagements it names — and in them only in the spaces it names, where it names
   any — reaches the assurance store only when opted in, and deletes what no history can restore only
   with a second opt-in. None of this is policy: no policy can lift it.
2. **Self-service.** Logging out, changing one's own password and managing one's own tokens need no role.
3. **The administrator floor.** A system administrator always reaches the administration operations. This is outside the
   policy language on purpose, so that no policy — and no absent or broken policy set — can lock every
   system administrator out.
4. **The policy** (`Authorizer`), asked whether this principal, with these groups, may take this action on
   this resource. An answer that carries an evaluation error is a denial.

The workspace's own authority (read-only mode, sync health, which root a write targets) is a separate
question, still answered by `mutation_policy.authorize` where a write executes.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Literal, Protocol

from src.application.access.grants import Grant
from src.application.operations.entry import ActionGroup, Operation
from src.domain.identity.principal import Principal, PrincipalId, SessionCredential, TokenCredential
from src.domain.identity.token_scope import TokenScope
from src.domain.operation_resource import (
    AssuranceResource,
    AssuranceStoreItem,
    ConfigurationResource,
    RepositoryResource,
    ResourceReference,
)

DenialReason = Literal[
    "token_never_administers",
    "session_required",
    "token_scope",
    "token_engagement",
    "token_space",
    "token_assurance",
    "token_destructive",
    "not_permitted",
    "no_clearance",
    "policy_error",
    "password_change_required",
]


@dataclass(frozen=True, slots=True)
class PrincipalFacts:
    """What the identity store says about a principal now, read in one snapshot.

    Everything a decision uses of the store is here, so the role assignments it is decided on are the ones
    that held at the generation it names — never a later reading of the same store.
    """

    system_administrator: bool
    groups: frozenset[str] = frozenset()
    #: The role assignments the principal holds itself or through `groups`.
    grants: tuple[Grant, ...] = ()
    #: The store instance and generation these facts were read at; empty where there is no store.
    epoch: str = ""
    generation: int = 0
    #: The first second at which one of these facts ends by itself — an account's, a membership's or an
    #: assignment's expiry — with no write to announce it. None where nothing here expires.
    valid_until: int | None = None


@dataclass(frozen=True, slots=True)
class AccessRequest:
    """One question to the policy. `resource` is resolved only if the policy asks for it."""

    principal_id: PrincipalId
    facts: PrincipalFacts
    action: ActionGroup
    operation_id: str
    resource: Callable[[], ResourceReference]
    engagement: str | None


@dataclass(frozen=True, slots=True)
class PolicyAnswer:
    permitted: bool
    #: The policies that determined the answer, for the decision log.
    determining: tuple[str, ...] = ()
    #: Policies whose evaluation failed. Any entry makes the answer a denial, whatever `permitted` says.
    errors: tuple[str, ...] = ()


class Authorizer(Protocol):
    """The policy adapter: what the shipped policies, the deployment's own and the principal's grants say."""

    def answer(self, request: AccessRequest) -> PolicyAnswer: ...


class PrincipalDirectory(Protocol):
    """Reads a principal's current facts. A principal it does not know has none: not a system administrator,
    no groups."""

    def facts_of(self, principal: Principal) -> PrincipalFacts: ...


@dataclass(frozen=True, slots=True)
class Permitted:
    determining: tuple[str, ...] = ()


@dataclass(frozen=True, slots=True)
class Denied:
    reason: DenialReason
    message: str
    determining: tuple[str, ...] = ()


Decision = Permitted | Denied

ADMINISTRATOR_FLOOR = "administrator-floor"
SELF_SERVICE = "self-service"


def reaches_assurance(operation: Operation, resource: Callable[[], ResourceReference]) -> bool:
    """Whether the operation is one of the assurance store's, by its name or by what it resolves to."""
    if operation.operation_id.startswith("assurance_"):
        return True
    try:
        return isinstance(resource(), AssuranceResource | AssuranceStoreItem)
    except ValueError:
        return False


def _token_ceiling(
    token: TokenCredential, operation: Operation, resource: Callable[[], ResourceReference], engagement: str | None,
) -> Denied | None:
    scope = token.scope
    if operation.action == "administer":
        return Denied("token_never_administers", "Administration needs a browser session; a token cannot do it.")
    if operation.session_only:
        return Denied("session_required", "This is done in a browser session; a token cannot do it.")
    if not scope.admits_action(operation.action):
        return Denied("token_scope", f"This token may not {operation.action}.")
    if engagement is None or not scope.admits_engagement(engagement):
        return Denied("token_engagement", "This token is not for the engagement this address serves.")
    if reaches_assurance(operation, resource):
        if not scope.assurance:
            return Denied("token_assurance", "This token does not reach the assurance store.")
    elif not _within_its_spaces(scope, resource):
        return Denied("token_space", "This token reaches only the spaces it names, and this is outside them.")
    if operation.irreversible and not scope.destructive:
        return Denied(
            "token_destructive", "This deletes what no version history can restore; the token was not made for that.",
        )
    return None


def _within_its_spaces(scope: TokenScope, resource: Callable[[], ResourceReference]) -> bool:
    """Whether what `resource` resolves to is in the spaces the token names. A token that names none is not
    narrowed. One that does reaches the engagement's content in those spaces, and the baseline, which is in
    no space; not the engagement as a whole, its configuration, or content in no space.

    A request about the engagement's content names no space — a resource is resolved before anything is
    looked up — so it is refused here and decided again for each space (`AccessRuntime._within_a_space`).
    One named in its body cannot be placed before the decision, and is refused."""
    if not scope.spaces:
        return True
    try:
        reference = resource()
    except ValueError:
        return False
    match reference:
        case RepositoryResource(scope="enterprise") | ConfigurationResource(scope="enterprise"):
            return True
        case RepositoryResource(space_id=space):
            return scope.admits_space(space)
        case ConfigurationResource():
            return False
        case _:
            return True


def decide(
    principal: Principal,
    operation: Operation,
    resource: Callable[[], ResourceReference],
    *,
    directory: PrincipalDirectory,
    authorizer: Authorizer,
    engagement: str | None,
) -> Decision:
    """Whether `principal` may perform `operation` on what `resource` resolves to."""
    credential = principal.credential
    if (
        isinstance(credential, SessionCredential) and credential.password_change_due
        and not operation.before_password_change
    ):
        return Denied(
            "password_change_required",
            "This account's password was set by someone else. Replace it with one of your own first.",
        )
    if principal.token is not None and (ceiling := _token_ceiling(principal.token, operation, resource, engagement)):
        return ceiling
    if operation.self_service:
        return Permitted((SELF_SERVICE,))
    facts = directory.facts_of(principal)
    if operation.action == "administer" and facts.system_administrator:
        return Permitted((ADMINISTRATOR_FLOOR,))
    answer = authorizer.answer(
        AccessRequest(principal.id, facts, operation.action, operation.operation_id, resource, engagement)
    )
    if answer.errors:
        return Denied("policy_error", "A policy could not be evaluated, so this is not permitted.", answer.errors)
    if not answer.permitted:
        return Denied("not_permitted", "You are not permitted to do this.", answer.determining)
    return Permitted(answer.determining)
