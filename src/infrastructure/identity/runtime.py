"""What a running backend knows about access: the mode, the client networks, and the identity store if it has one.

Composed once per process. A single-user backend (`auth.mode: none`) has no identity store. A backend that
serves accounts opens its store and journal here, and is not started over a store that is behind its
journal: the refusal names the command that brings the two back in step.
"""

from __future__ import annotations

import functools
import logging
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from urllib.parse import urlsplit

from src.application.access.acting import CommitAttribution
from src.application.access.activation import (
    ActivationRecord,
    ActivePolicySet,
    PolicyEngine,
    PolicyPreview,
    Subject,
    account_subjects,
    reference_subjects,
)
from src.application.access.authorization import (
    Decision,
    Denied,
    Permitted,
    PrincipalFacts,
    decide,
    reaches_assurance,
)
from src.application.access.clearance import HTTP_DEFAULT_CAP, AssuranceReach, clearance_of, reach
from src.application.access.decision_log import DecisionLog, log_decision
from src.application.access.grants import current_grants
from src.application.access.principal_facts import facts_at, implicit_facts
from src.application.access.reader_visibility import NO_SPACES, SHARED_KIND, SpaceContent, visibility_of
from src.application.access.scope_mask import (
    Cell,
    MaskAction,
    MaskCache,
    MaskKey,
    ScopeMask,
    compute_mask,
    credential_ceiling,
    grid_cells,
)
from src.application.artifacts.visibility import NOTHING, VisibilityScope
from src.application.identity.assurance_transport import http_cap
from src.application.identity.context import Identity
from src.application.identity.password_link_mail import LinkTemplates
from src.application.identity.ports import IdentityView
from src.application.identity.spaces import content_of
from src.application.mail import Mailer, NoMailer
from src.application.operations.confined_writes import JUDGED_WHERE_PUBLISHED
from src.application.operations.entry import Operation
from src.config.auth_settings import AuthSettings, auth_settings_from
from src.domain.clock import epoch_seconds
from src.domain.identity.client_networks import ClientNetworks
from src.domain.identity.principal import ImplicitCredential, Principal
from src.domain.operation_resource import RepositoryResource, ResourceReference
from src.domain.repository.artifact_location import ARTIFACT_KIND_NAMES
from src.domain.repository.groups import SPACE_KINDS
from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer
from src.infrastructure.identity.oidc_client import SingleSignOn

logger = logging.getLogger(__name__)

def _one_line(text: str) -> str:
    """`text` as it may stand in an author line or a trailer: no line breaks, no angle brackets or quotes."""
    return " ".join(text.translate(_UNSAFE_IN_ATTRIBUTION).split()) or "unnamed"


_UNSAFE_IN_ATTRIBUTION = str.maketrans({"<": None, ">": None, '"': "'", "\r": " ", "\n": " ", "\x00": None})


@dataclass(frozen=True, slots=True)
class _FactsIn:
    """A principal's facts from a view the caller already holds."""

    view: IdentityView

    def facts_of(self, principal: Principal) -> PrincipalFacts:
        if isinstance(principal.credential, ImplicitCredential):
            return implicit_facts(principal.id)
        return facts_at(self.view, principal.id, epoch_seconds())


def cedar_engine(policies: str) -> PolicyEngine:
    """The policy engine over the shipped policies and `policies`."""
    from src.infrastructure.access.cedar_authorizer import CedarAuthorizer  # noqa: PLC0415

    return CedarAuthorizer(deployment_policies=policies)


class AccessUnavailable(RuntimeError):
    """The backend cannot serve accounts as configured; the message says what to do."""


@dataclass(frozen=True, slots=True)
class AccessRuntime:
    settings: AuthSettings
    networks: ClientNetworks
    #: None in a single-user backend.
    identity: Identity | None
    #: The engagement this process serves, by its name in the workspace; what a token's scope must name.
    engagement: str | None = None
    #: Where decisions are recorded; None in a backend without accounts, which has one user and no log.
    decision_log: DecisionLog | None = None
    #: The policy adapter: the shipped policies and the deployment's own, over the grants that hold now.
    authorizer: ActivePolicySet = field(default_factory=lambda: ActivePolicySet(cedar_engine))
    masks: MaskCache = field(default_factory=MaskCache)
    #: The identity provider logins may come through; None where the deployment configured none.
    sso: SingleSignOn | None = None
    #: The MCP authorization server; None unless the deployment serves accounts over HTTPS.
    oauth: McpAuthorizationServer | None = None
    #: Another source for what each space holds of the engagement than the access store — which is where
    #: spaces are kept, and what is read where this is None. For a test that states the content directly.
    spaces: Callable[[], SpaceContent] | None = None
    #: The entity types present in an engagement's repository and the baseline it is read over, by the
    #: engagement's name: what the grid is drawn over by type. None: the grid has no type axis.
    entity_types: Callable[[str | None], Iterable[str]] | None = None
    #: Every engagement this process serves, with the reader of its spaces; None where it serves the one
    #: this runtime is for. A policy set is one for the deployment, so it is verified over all of them.
    served: Callable[[], Sequence[tuple[str, Callable[[], SpaceContent] | None]]] | None = None
    #: The engagement the assurance store belongs to. There is one store per deployment and it is one
    #: engagement's: its operations are refused under every other engagement's address. None where the
    #: process serves one engagement and the question does not arise.
    assurance_engagement: str | None = None
    #: What outbound e-mail is handed to; the mailer that sends nothing where no mail server is configured.
    mailer: Mailer = field(default_factory=NoMailer)
    #: The deployment's own wording of the messages that carry a password link, where it states any.
    link_templates: LinkTemplates = field(default_factory=LinkTemplates)

    @property
    def accounts(self) -> Identity:
        if self.identity is None:
            raise AccessUnavailable("This backend runs without accounts (auth.mode: none).")
        return self.identity

    def facts_of(self, principal: Principal) -> PrincipalFacts:
        """What the store says about the principal now. One that carries no credential — the local user,
        the server's own work — owns the deployment; one the store does not know owns nothing."""
        if isinstance(principal.credential, ImplicitCredential):
            return implicit_facts(principal.id)
        if self.identity is None:
            return PrincipalFacts(system_administrator=False)
        with self.identity.store.reading() as view:
            return facts_at(view, principal.id, epoch_seconds())

    def mask_of(self, principal: Principal) -> ScopeMask:
        """What `principal` may read and write here, cell by cell: cached under the state it was computed
        from, and computed again as soon as the store, the policy set or the clock has left that state."""
        now = epoch_seconds()
        epoch, generation = "", 0
        if self.identity is not None and not isinstance(principal.credential, ImplicitCredential):
            with self.identity.store.reading() as view:
                meta = view.meta()
            epoch, generation = meta.epoch, meta.generation
        cells = self.grid()
        key = MaskKey(
            self.engagement, principal.id, credential_ceiling(principal), self.authorizer.activation_id,
            epoch, generation, frozenset(cell.space for cell in cells if cell.space is not None),
            frozenset(cell.artifact_type for cell in cells if cell.artifact_type),
        )
        if (held := self.masks.get(key, now)) is not None:
            return held
        facts = self.facts_of(principal)
        mask = compute_mask(principal, facts, engagement=self.engagement, cells=cells, authorizer=self.authorizer)
        self.masks.put(mask)
        return mask

    def declared_spaces(self) -> frozenset[str] | None:
        """The spaces the served engagement declares now; None where this process has no registry to ask."""
        if self.spaces is None and self.identity is None:
            return None
        return frozenset(self._content())

    def _content(self) -> SpaceContent:
        """What each of the deployment's spaces holds of this runtime's engagement: read from the access
        store, where spaces are kept, unless whoever composed the runtime handed it another source."""
        if self.spaces is not None:
            return self.spaces()
        if self.identity is None:
            return NO_SPACES
        with self.identity.store.reading() as view:
            return content_of(view, self.engagement)

    def at(self, engagement: str, spaces: Callable[[], SpaceContent] | None) -> AccessRuntime:
        """This runtime for a request about `engagement`: the same accounts, policies, masks and log,
        deciding for that engagement and its spaces."""
        if engagement == self.engagement:
            return self
        return replace(self, engagement=engagement, spaces=spaces)

    def reads_something_here(self, principal: Principal) -> bool:
        """Whether `principal` reads anything of this runtime's engagement — what makes it exist for them."""
        return any(cell.repository == self.engagement for cell in self.mask_of(principal).readable)

    def visibility_of(self, principal: Principal | None) -> VisibilityScope:
        """The repository content `principal` reads: everything where the mask admits everything, nothing
        for a request made by nobody."""
        return self._scope_of(principal, "read")

    def writable_of(self, principal: Principal | None) -> VisibilityScope:
        """The repository content `principal` may change: what a write's effects are held to."""
        return self._scope_of(principal, "write")

    def _scope_of(self, principal: Principal | None, action: MaskAction) -> VisibilityScope:
        if principal is None:
            return NOTHING
        return visibility_of(
            self.mask_of(principal), engagement=self.engagement, kinds=ARTIFACT_KIND_NAMES,
            content=self._content(), action=action,
        )

    def grid(self) -> tuple[Cell, ...]:
        """Every cell this deployment decides over now: the wholes, each space the engagement declares, and
        each space a grant names — a grant on a space nobody declared still decides something."""
        spaces: set[str] = set(self.declared_spaces() or ())
        if self.identity is not None:
            with self.identity.store.reading() as view:
                spaces |= {
                    grant.scope.space for grant in current_grants(view, epoch_seconds())
                    if grant.scope.space is not None
                }
        types = self.entity_types(self.engagement) if self.entity_types is not None else ()
        return grid_cells(self.engagement, spaces, ARTIFACT_KIND_NAMES, types)

    def subjects(self) -> tuple[Subject, ...]:
        """Whom a policy set is evaluated for: the kinds of subject every deployment has, and its accounts."""
        if self.identity is None:
            return reference_subjects(self.engagement)
        with self.identity.store.reading() as view:
            return (*reference_subjects(self.engagement), *account_subjects(view, epoch_seconds()))

    def _everywhere(self) -> tuple[AccessRuntime, ...]:
        """This runtime for each engagement the process serves; itself where it serves this one alone."""
        served = self.served() if self.served is not None else ()
        # Each with its own spaces, this one included: the runtime asked may have been made without them.
        return tuple(replace(self, engagement=name, spaces=spaces) for name, spaces in served) or (self,)

    def grid_everywhere(self) -> tuple[Cell, ...]:
        """Every cell the deployment decides over: the grid of each engagement served, each cell once."""
        return tuple(dict.fromkeys(cell for here in self._everywhere() for cell in here.grid()))

    def subjects_everywhere(self) -> tuple[Subject, ...]:
        """Whom a policy set is evaluated for across the deployment: the reference holders of each role on
        each engagement served, and the accounts."""
        return tuple(dict.fromkeys(subject for here in self._everywhere() for subject in here.subjects()))

    def problems_of(self, policies: str) -> tuple[str, ...]:
        return self.authorizer.problems_of(
            policies, subjects=self.subjects_everywhere(), cells=self.grid_everywhere(),
            engagement=self.engagement,
        )

    def preview(self, policies: str) -> PolicyPreview:
        """What activating `policies` would change for this deployment's subjects, and why it may not —
        in every engagement served, whichever address the question came by."""
        return self.authorizer.preview(
            policies, subjects=self.subjects_everywhere(), cells=self.grid_everywhere(),
            engagement=self.engagement,
        )

    def activate(self, policies: str, *, by: str) -> ActivationRecord:
        """Put `policies` in force for this deployment; raises `PolicySetInvalid` and changes nothing."""
        return self.authorizer.activate(
            policies, by=by, now=epoch_seconds(), subjects=self.subjects_everywhere(),
            cells=self.grid_everywhere(), engagement=self.engagement,
        )

    def attribution_of(self, principal: Principal) -> CommitAttribution | None:
        """How a change the principal asks for is attributed in version history; None for the service.

        The name and address are the account's own where it has them. An account without an e-mail address
        is given one made from its opaque id and the deployment's host, so the author line is well formed
        and names nobody else. Everything is flattened to one line: a display name or a token name is
        the user's own text, and a line break in it would start a trailer of the user's choosing.
        """
        if self.identity is None or isinstance(principal.credential, ImplicitCredential):
            return None
        with self.identity.store.reading() as view:
            account = view.account(principal.id)
        login = _one_line(account.login if account and account.login else principal.id)
        host = urlsplit(self.settings.public_origin or "").hostname or "localhost"
        via = f' via token "{_one_line(principal.token.name)}"' if principal.token is not None else ""
        return CommitAttribution(
            author_name=_one_line(account.display_name if account and account.display_name else login),
            author_email=_one_line(account.email if account and account.email else f"{principal.id}@{host}"),
            requested_by=f"{login}{via}", account=login,
        )

    def assurance_reach_of(self, principal: Principal) -> AssuranceReach:
        """How far into the assurance store `principal` reads and writes here: the one ceiling every
        assurance read of a unit of work uses, built where its exposure policy is (`access.clearance`)."""
        from src.config.storage_settings import storage_assurance_max_classification  # noqa: PLC0415

        cleared = clearance_of(principal, directory=self, authorizer=self.authorizer, engagement=self.engagement)
        return reach(
            deployment_ceiling=storage_assurance_max_classification(), clearance=cleared,
            transport_cap=self._transport_cap(),
        )

    @property
    def serves_accounts_over_http(self) -> bool:
        """Whether accounts are served over plain HTTP: where the assurance store's transport cap applies."""
        return self.settings.required and self.settings.transport == "http"

    def _transport_cap(self) -> str | None:
        """What plain HTTP lets the store serve to accounts: TLP:GREEN unless a system administrator stated
        another level (`identity.assurance_transport`); None where nothing about the transport caps it."""
        if not self.serves_accounts_over_http:
            return None
        if self.identity is None:
            return HTTP_DEFAULT_CAP
        with self.identity.store.reading() as view:
            return http_cap(view)

    def would_permit(
        self, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference],
    ) -> Decision:
        """Whether `principal` could perform `operation` here — asked to decide what to offer, and not logged."""
        if self._is_another_engagements_assurance(operation, resource):
            return Denied("assurance_elsewhere", "The assurance store belongs to another engagement.")
        decision = self._decided(principal, operation, resource)
        if isinstance(decision, Denied) and decision.reason == "not_permitted" and _is_placed_in_a_space(operation):
            return self._within_a_space(principal, operation, resource, decision)
        return decision

    def _is_another_engagements_assurance(
        self, operation: Operation, resource: Callable[[], ResourceReference],
    ) -> bool:
        """Whether this is an operation of the assurance store asked under an engagement the store is not
        the store of. Said before anything else is decided, and without naming the engagement it is."""
        home = self.assurance_engagement
        return home is not None and self.engagement != home and reaches_assurance(operation, resource)

    def _decided(
        self, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference],
    ) -> Decision:
        return decide(
            principal, operation, resource, directory=self, authorizer=self.authorizer, engagement=self.engagement,
        )

    def _within_a_space(
        self, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference],
        refused: Denied,
    ) -> Decision:
        """An operation on the engagement that was refused for the engagement as a whole, decided again for
        each of its spaces: it is permitted where the same operation is permitted in one of them.

        A read names a kind of content or one artifact, never the space it is in — a resource is resolved
        from the request alone, before anything is looked up. Which rows the reader then gets is the
        visibility scope's, bound to the same request: content of another space is absent from every answer,
        and an artifact there is not found, as an unknown one is not. So this decides only that there is
        something here the principal reads; the engine is asked each time, and a `forbid` on the operation
        refuses it in every space as it does for the whole.

        **A write is placed only where it is judged.** A write names one artifact and may change others,
        so being let through here is not what confines it: its transaction is, which refuses whatever
        reaches outside the writer's spaces (`artifacts.write_effects`). The write operations every change
        of which is published through such a transaction are a register (`operations.confined_writes`);
        any other write takes a role on the engagement.
        """
        try:
            reference = resource()
        except ValueError:
            # Its identity is in its body, which is not read before the decision: the engine decided it on
            # the engagement as a whole, and there is no kind to place in a space.
            return refused
        if not isinstance(reference, RepositoryResource) or reference.space_id is not None:
            return refused
        if reference.scope == "enterprise" or self.engagement is None:
            return refused
        if reference.kind == SHARED_KIND:
            # Shared by every reader of the engagement, unless a policy said otherwise by name.
            shared = not refused.determining and self.reads_something_here(principal)
            return Permitted((READS_THE_ENGAGEMENT,)) if shared else refused
        if not (reference.kind in SPACE_KINDS or (reference.kind is None and reference.across_rows)):
            # Not something a space holds a part of: a candidate, a scratchpad, the working tree, the
            # history. Its answers are not selected row by row, so only a role on the engagement reads it.
            return refused
        spaces = sorted({cell.space for cell in self.grid() if cell.space is not None})
        for space in spaces:
            placed = replace(reference, space_id=space)
            decision = self._decided(principal, operation, lambda placed=placed: placed)
            if isinstance(decision, Permitted):
                return decision
        return refused

    def would_permit_in(
        self, view: IdentityView, principal: Principal, operation: Operation,
        resource: Callable[[], ResourceReference],
    ) -> Decision:
        """`would_permit`, judged on the state of the store `view` holds — for a rule that is checked
        inside the change it guards, where reading the store again would be reading another state."""
        return decide(
            principal, operation, resource, directory=_FactsIn(view), authorizer=self.authorizer,
            engagement=self.engagement,
        )

    def decide(
        self, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference],
    ) -> Decision:
        """Whether `principal` may perform `operation` here: the one decision routes and tools ask for
        before acting. Recorded in the decision log where there is one."""
        decision = self.would_permit(principal, operation, resource)
        if self.decision_log is not None:
            log_decision(
                self.decision_log, principal, operation, resource, decision, engagement=self.engagement,
                now=epoch_seconds(),
            )
        return decision


def _is_placed_in_a_space(operation: Operation) -> bool:
    """Whether a role in a space can open the operation at all: a read, or a write that is judged where
    it is published."""
    return operation.action == "read" or operation.operation_id in JUDGED_WHERE_PUBLISHED


#: What a decision says determined it where a reader of the engagement reads what all its readers share.
READS_THE_ENGAGEMENT = "reads-the-engagement"


@functools.cache
def single_user_access() -> AccessRuntime:
    """A backend without accounts, whatever the settings document says about the rest.

    The same engine and the same shipped policies decide here as where accounts are served: the one user is
    a system administrator, and system administrators reach everything. Built once per process; it holds no state.
    """
    return AccessRuntime(
        settings=auth_settings_from({}), networks=ClientNetworks.of(accepted=(), proxies=()), identity=None,
    )
