"""What a running backend knows about access: the mode, the client networks, and the identity store if it has one.

Composed once per process. A single-user backend (`auth.mode: none`) has no identity store. A backend that
serves accounts opens its store and journal here, and is not started over a store that is behind its
journal: the refusal names the command that brings the two back in step.
"""

from __future__ import annotations

import functools
import logging
import os
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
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
from src.application.access.authorization import Decision, PrincipalFacts, decide
from src.application.access.decision_log import DecisionLog, log_decision
from src.application.access.grants import current_grants
from src.application.access.principal_facts import facts_at
from src.application.access.scope_mask import (
    Cell,
    MaskCache,
    MaskKey,
    ScopeMask,
    compute_mask,
    credential_ceiling,
    grid_cells,
)
from src.application.identity.accounts import purge_deactivated
from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.oauth_grants import OAuthLifetimes
from src.application.identity.ports import IdentityView
from src.application.identity.restoration import store_behind_journal
from src.application.operations.entry import Operation
from src.config.auth_settings import AuthSettings, auth_settings_from
from src.config.secret_files import read_secret_file, secret_file_variable
from src.domain.clock import epoch_seconds
from src.domain.identity.client_networks import ClientNetworks
from src.domain.identity.principal import ImplicitCredential, Principal
from src.domain.operation_resource import ResourceReference
from src.domain.repository.artifact_location import ARTIFACT_KIND_NAMES
from src.domain.repository.repo_layout import RUNTIME_STATE_DIR
from src.infrastructure.access.sqlite_decision_log import DECISION_LOG_FILE, SqliteDecisionLog
from src.infrastructure.access.sqlite_policy_activations import POLICY_ACTIVATIONS_FILE, SqlitePolicyActivations
from src.infrastructure.identity.argon2_hasher import Argon2idHasher
from src.infrastructure.identity.jsonl_journal import JsonlRevocationJournal
from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer
from src.infrastructure.identity.oidc_client import SingleSignOn
from src.infrastructure.identity.sqlite_store import SqliteIdentityStore

logger = logging.getLogger(__name__)

#: The secret that keys the hashes of session ids and tokens. Given as a file only.
PEPPER_VARIABLE = "ARCH_IDENTITY_PEPPER"
RESTORE_COMMAND = "arch-identity restore"

_MINIMUM_PEPPER_LENGTH = 32
#: Where an operator reads what the pepper is and how each kind of deployment provides it. Every refusal
#: about the pepper ends with this, and a test holds the page and the heading to exist.
PEPPER_GUIDE = "docs/reference/access-configuration.md#the-identity-pepper"
_SEE_THE_GUIDE = f" See {PEPPER_GUIDE}."
_STORE_FILE = "identity.sqlite3"
_DAY = 86400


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
            return PrincipalFacts(system_owner=True)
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

    @property
    def accounts(self) -> Identity:
        if self.identity is None:
            raise AccessUnavailable("This backend runs without accounts (auth.mode: none).")
        return self.identity

    def facts_of(self, principal: Principal) -> PrincipalFacts:
        """What the store says about the principal now. One that carries no credential — the local owner,
        the server's own work — owns the deployment; one the store does not know owns nothing."""
        if isinstance(principal.credential, ImplicitCredential):
            return PrincipalFacts(system_owner=True)
        if self.identity is None:
            return PrincipalFacts(system_owner=False)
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
        key = MaskKey(
            self.engagement, principal.id, credential_ceiling(principal), self.authorizer.activation_id,
            epoch, generation,
        )
        if (held := self.masks.get(key, now)) is not None:
            return held
        facts = self.facts_of(principal)
        spaces = {grant.scope.space for grant in facts.grants if grant.scope.space is not None}
        mask = compute_mask(
            principal, facts, engagement=self.engagement,
            cells=grid_cells(self.engagement, spaces, ARTIFACT_KIND_NAMES), authorizer=self.authorizer,
        )
        self.masks.put(mask)
        return mask

    def grid(self) -> tuple[Cell, ...]:
        """Every cell this deployment decides over now: the wholes, and each space a grant names."""
        spaces: set[str] = set()
        if self.identity is not None:
            with self.identity.store.reading() as view:
                spaces = {
                    grant.scope.space for grant in current_grants(view, epoch_seconds())
                    if grant.scope.space is not None
                }
        return grid_cells(self.engagement, spaces, ARTIFACT_KIND_NAMES)

    def subjects(self) -> tuple[Subject, ...]:
        """Whom a policy set is evaluated for: the kinds of subject every deployment has, and its accounts."""
        if self.identity is None:
            return reference_subjects(self.engagement)
        with self.identity.store.reading() as view:
            return (*reference_subjects(self.engagement), *account_subjects(view, epoch_seconds()))

    def problems_of(self, policies: str) -> tuple[str, ...]:
        return self.authorizer.problems_of(
            policies, subjects=self.subjects(), cells=self.grid(), engagement=self.engagement,
        )

    def preview(self, policies: str) -> PolicyPreview:
        """What activating `policies` would change for this deployment's subjects, and why it may not."""
        return self.authorizer.preview(
            policies, subjects=self.subjects(), cells=self.grid(), engagement=self.engagement,
        )

    def activate(self, policies: str, *, by: str) -> ActivationRecord:
        """Put `policies` in force for this deployment; raises `PolicySetInvalid` and changes nothing."""
        return self.authorizer.activate(
            policies, by=by, now=epoch_seconds(), subjects=self.subjects(), cells=self.grid(),
            engagement=self.engagement,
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
            requested_by=f"{login}{via}",
        )

    def would_permit(
        self, principal: Principal, operation: Operation, resource: Callable[[], ResourceReference],
    ) -> Decision:
        """Whether `principal` could perform `operation` here — asked to decide what to offer, and not logged."""
        return decide(
            principal, operation, resource, directory=self, authorizer=self.authorizer, engagement=self.engagement,
        )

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


@functools.cache
def single_user_access() -> AccessRuntime:
    """A backend without accounts, whatever the settings document says about the rest.

    The same engine and the same shipped policies decide here as where accounts are served: the one user is
    a system owner, and owners reach everything. Built once per process; it holds no state.
    """
    return AccessRuntime(
        settings=auth_settings_from({}), networks=ClientNetworks.of(accepted=(), proxies=()), identity=None,
    )


def read_pepper() -> bytes:
    """The deployment's pepper, from the file `ARCH_IDENTITY_PEPPER_FILE` names. [I-6: never inline.]"""
    if os.environ.get(PEPPER_VARIABLE):
        raise AccessUnavailable(
            f"{PEPPER_VARIABLE} is set in the environment. Give the pepper as a file instead: put it in a file "
            f"readable only by the backend's user and name that file in {secret_file_variable(PEPPER_VARIABLE)}."
            + _SEE_THE_GUIDE
        )
    pepper = read_secret_file(secret_file_variable(PEPPER_VARIABLE))
    if pepper is None:
        raise AccessUnavailable(
            f"auth.mode: required needs {secret_file_variable(PEPPER_VARIABLE)}: the path of a file holding at "
            f"least {_MINIMUM_PEPPER_LENGTH} random characters, kept outside the identity store's volume. "
            "Create one with: head -c 48 /dev/urandom | base64 > <file>; chmod 600 <file>."
            + _SEE_THE_GUIDE
        )
    if len(pepper) < _MINIMUM_PEPPER_LENGTH:
        raise AccessUnavailable(
            f"The pepper in {secret_file_variable(PEPPER_VARIABLE)} has {len(pepper)} characters; it needs at "
            f"least {_MINIMUM_PEPPER_LENGTH}."
            + _SEE_THE_GUIDE
        )
    return pepper.encode("utf-8")


def identity_paths(settings: AuthSettings, workspace: Path) -> tuple[Path, Path]:
    """Where the store file and the journal directory are: the settings, else under the workspace's state."""
    state = workspace / RUNTIME_STATE_DIR
    store = Path(settings.identity_store).expanduser() if settings.identity_store else state / "identity"
    journal = (
        Path(settings.revocation_journal).expanduser() if settings.revocation_journal else state / "identity-journal"
    )
    return (store if store.suffix else store / _STORE_FILE), journal


def open_identity(settings: AuthSettings, workspace: Path) -> Identity:
    """The identity context over the configured store and journal, without judging their state."""
    store_path, journal_directory = identity_paths(settings, workspace)
    return Identity(
        store=SqliteIdentityStore(store_path),
        journal=JsonlRevocationJournal(journal_directory),
        hasher=Argon2idHasher(),
        pepper=read_pepper(),
        password_logins=(
            frozenset(login.casefold() for login in settings.break_glass_logins)
            if settings.password_login == "break_glass" else None
        ),
        periods=IdentityPeriods(
            session_idle_seconds=settings.session_idle_seconds,
            session_absolute_seconds=settings.session_absolute_seconds,
            login_failure_limit=settings.login_failure_limit,
            login_lock_seconds=settings.login_lock_seconds,
            token_default_days=settings.token_default_days,
            token_max_days=settings.token_max_days,
            deactivated_retention_days=settings.deactivated_retention_days,
        ),
    )


def _refuse_a_store_behind_its_journal(identity: Identity) -> None:
    with identity.store.reading() as view:
        behind = store_behind_journal(view.meta(), identity.journal.entries())
    if behind is not None:
        raise AccessUnavailable(
            f"Not serving: {behind.reason}. Credentials revoked since may work again. Bring the store and the "
            f"journal back in step with `{RESTORE_COMMAND}`; it replays the journal and ends every session and "
            "token, so everyone logs in again."
        )


def _keep_to_the_retention_periods(identity: Identity, settings: AuthSettings, store_path: Path) -> None:
    now = epoch_seconds()
    if settings.journal_retention_is_shorter_than_backups:
        logger.warning(
            "auth.revocation_journal_retention_days (%s) is shorter than auth.declared_backup_retention_days (%s): "
            "restoring a backup older than the journal reaches would bring back what was revoked in between.",
            settings.revocation_journal_retention_days, settings.declared_backup_retention_days,
        )
    journal_path = identity.journal.path  # type: ignore[attr-defined]
    if journal_path.parent.stat().st_dev == store_path.parent.stat().st_dev:
        logger.warning(
            "The revocation journal (%s) is on the same filesystem as the identity store (%s). Keep it on a "
            "volume of its own, so that restoring the store does not also restore the journal.",
            journal_path.parent, store_path.parent,
        )
    purged = purge_deactivated(identity, now=now)
    if purged:
        logger.info("Purged the identity records of %d deactivated account(s)", len(purged))
    if (kept_days := settings.journal_retention_days) is not None:
        identity.journal.drop_before(now - kept_days * _DAY)


def open_access(settings: AuthSettings, *, workspace: Path, engagement: str | None) -> AccessRuntime:
    """The access runtime for a backend starting now. Raises `AccessUnavailable` where it must not start."""
    networks = ClientNetworks.of(accepted=settings.client_networks, proxies=settings.trusted_proxies)
    if not settings.required:
        return AccessRuntime(settings=settings, networks=networks, identity=None, engagement=engagement)
    identity = open_identity(settings, workspace)
    _refuse_a_store_behind_its_journal(identity)
    store_path = identity_paths(settings, workspace)[0]
    _keep_to_the_retention_periods(identity, settings, store_path)
    decision_log = open_decision_log(settings, workspace)
    decision_log.drop_before(epoch_seconds() - settings.decision_log_retention_days * _DAY)
    activations = SqlitePolicyActivations(store_path.parent / POLICY_ACTIVATIONS_FILE)
    access = AccessRuntime(
        settings=settings, networks=networks, identity=identity, engagement=engagement, decision_log=decision_log,
        authorizer=ActivePolicySet(cedar_engine, activations=activations),
        sso=_single_sign_on(settings),
        oauth=mcp_authorization_server(settings, identity, engagement),
    )
    _resume_the_policy_set(access)
    return access


def mcp_authorization_server(
    settings: AuthSettings, identity: Identity, engagement: str | None,
) -> McpAuthorizationServer | None:
    """The authorization server MCP clients obtain tokens from, where this deployment serves one."""
    if not settings.serves_mcp_oauth or settings.public_origin is None:
        return None
    return McpAuthorizationServer(
        identity, issuer=settings.public_origin, engagement=engagement,
        lifetimes=OAuthLifetimes(settings.mcp_oauth_access_seconds, settings.mcp_oauth_refresh_seconds),
    )


#: The client secret this deployment was given by its identity provider. Given as a file only, like the
#: pepper; a public client, bound by PKCE alone, has none.
OIDC_CLIENT_SECRET_VARIABLE = "ARCH_OIDC_CLIENT_SECRET"


def _single_sign_on(settings: AuthSettings) -> SingleSignOn | None:
    if not settings.single_sign_on:
        return None
    if os.environ.get(OIDC_CLIENT_SECRET_VARIABLE):
        raise AccessUnavailable(
            f"{OIDC_CLIENT_SECRET_VARIABLE} is set in the environment. Give the client secret as a file instead "
            f"and name that file in {secret_file_variable(OIDC_CLIENT_SECRET_VARIABLE)}."
        )
    return SingleSignOn(
        settings, client_secret=read_secret_file(secret_file_variable(OIDC_CLIENT_SECRET_VARIABLE)),
    )


def _resume_the_policy_set(access: AccessRuntime) -> None:
    """Take up the set last activated, and leave system owners a notice where it holds something back."""
    now = epoch_seconds()
    told = access.authorizer.resume(
        now=now, subjects=access.subjects(), cells=access.grid(), engagement=access.engagement,
    )
    if told is not None:
        logger.warning("%s", told)
        with access.accounts.store.writing() as change:
            change.add_notice(at=now, kind="policy-set", detail=told)


def open_decision_log(settings: AuthSettings, workspace: Path) -> SqliteDecisionLog:
    """The decision log of this deployment: a file of its own beside the identity store."""
    return SqliteDecisionLog(identity_paths(settings, workspace)[0].parent / DECISION_LOG_FILE)
