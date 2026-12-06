"""Opening a deployment's access at start-up: its secrets, its stores, and what must hold before it serves.

A backend that serves accounts opens its identity store and journal here, reads the pepper, takes up the
policy set that was last activated, and is not started over a store that is behind its journal: the
refusal names the command that brings the two back in step. What it hands back is the `AccessRuntime`
the process then decides with.
"""

from __future__ import annotations

import logging
import os
from collections.abc import Callable, Iterable, Sequence
from pathlib import Path

from src.application.access.activation import (
    ActivePolicySet,
)
from src.application.access.reader_visibility import SpaceContent
from src.application.identity.accounts import purge_deactivated
from src.application.identity.context import Identity, IdentityPeriods
from src.application.identity.oauth_grants import OAuthLifetimes
from src.application.identity.password_link_mail import (
    TEMPLATE_NAMES,
    LinkTemplates,
    MailTemplateInvalid,
    parse_template,
)
from src.application.identity.restoration import store_behind_journal
from src.application.mail import Mailer, NoMailer
from src.config.auth_settings import AuthSettings
from src.config.mail_settings import MailSettingsInvalid, mail_settings
from src.config.secret_files import read_secret_file, secret_file_variable
from src.domain.clock import epoch_seconds
from src.domain.identity.client_networks import ClientNetworks
from src.domain.repository.repo_layout import RUNTIME_STATE_DIR
from src.infrastructure.access.sqlite_decision_log import DECISION_LOG_FILE, SqliteDecisionLog
from src.infrastructure.access.sqlite_policy_activations import POLICY_ACTIVATIONS_FILE, SqlitePolicyActivations
from src.infrastructure.identity.argon2_hasher import Argon2idHasher
from src.infrastructure.identity.breached_passwords import RangeFiles
from src.infrastructure.identity.jsonl_journal import JsonlRevocationJournal
from src.infrastructure.identity.mcp_oauth import McpAuthorizationServer
from src.infrastructure.identity.oauth_client_documents import ClientAdmission
from src.infrastructure.identity.oidc_client import SingleSignOn
from src.infrastructure.identity.runtime import AccessRuntime, AccessUnavailable, cedar_engine
from src.infrastructure.identity.sqlite_store import SqliteIdentityStore
from src.infrastructure.mail.smtp_mailer import SmtpMailer, read_mail_password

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


def _breached_passwords(settings: AuthSettings) -> RangeFiles | None:
    if settings.breached_passwords is None:
        return None
    try:
        return RangeFiles(Path(settings.breached_passwords).expanduser())
    except ValueError as missing:
        raise AccessUnavailable(f"{missing}." + _SEE_THE_GUIDE) from missing


def open_identity(settings: AuthSettings, workspace: Path) -> Identity:
    """The identity context over the configured store and journal, without judging their state."""
    store_path, journal_directory = identity_paths(settings, workspace)
    return Identity(
        store=SqliteIdentityStore(store_path),
        journal=JsonlRevocationJournal(journal_directory),
        hasher=Argon2idHasher(),
        pepper=read_pepper(),
        host_name=settings.public_host,
        breached_passwords=_breached_passwords(settings),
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
            invite_seconds=settings.invite_seconds,
            reset_seconds=settings.reset_seconds,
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


def open_access(
    settings: AuthSettings, *, workspace: Path, engagement: str | None,
    spaces: Callable[[], SpaceContent] | None = None,
    served: Callable[[], Sequence[tuple[str, Callable[[], SpaceContent] | None]]] | None = None,
    entity_types: Callable[[str | None], Iterable[str]] | None = None,
) -> AccessRuntime:
    """The access runtime for a backend starting now. Raises `AccessUnavailable` where it must not start."""
    networks = ClientNetworks.of(accepted=settings.client_networks, proxies=settings.trusted_proxies)
    if not settings.required:
        return AccessRuntime(
            settings=settings, networks=networks, identity=None, engagement=engagement, spaces=spaces, served=served,
        )
    identity = open_identity(settings, workspace)
    _refuse_a_store_behind_its_journal(identity)
    store_path = identity_paths(settings, workspace)[0]
    _keep_to_the_retention_periods(identity, settings, store_path)
    decision_log = open_decision_log(settings, workspace)
    decision_log.drop_before(epoch_seconds() - settings.decision_log_retention_days * _DAY)
    mailer, link_templates = open_mail()
    activations = SqlitePolicyActivations(store_path.parent / POLICY_ACTIVATIONS_FILE)
    access = AccessRuntime(
        settings=settings, networks=networks, identity=identity, engagement=engagement, decision_log=decision_log,
        authorizer=ActivePolicySet(cedar_engine, activations=activations),
        sso=_single_sign_on(settings),
        oauth=mcp_authorization_server(settings, identity, engagement),
        spaces=spaces,
        served=served,
        entity_types=entity_types,
        mailer=mailer,
        link_templates=link_templates,
    )
    _resume_the_policy_set(access)
    return access


def open_mail() -> tuple[Mailer, LinkTemplates]:
    """The mailer the `mail:` section asks for, and the deployment's own wording of what it sends.

    A section or a template that cannot be acted on stops the start, as a half-configured identity
    provider does: a deployment that meant to send mail must not run sending none, and a template with a
    mistake in it must not be found by the first person who needs a password."""
    try:
        settings = mail_settings()
        if settings is None:
            return NoMailer(), LinkTemplates()
        stated = {}
        for name, file in settings.templates:
            try:
                text = file.read_text(encoding="utf-8")
            except (OSError, UnicodeDecodeError) as unreadable:
                raise MailTemplateInvalid(
                    f"mail.templates.{name}: {file} cannot be read ({type(unreadable).__name__})."
                ) from unreadable
            stated[TEMPLATE_NAMES[name]] = parse_template(text, source=f"mail.templates.{name} ({file})")
        return SmtpMailer(settings, password=read_mail_password()), LinkTemplates(stated)
    except (MailSettingsInvalid, MailTemplateInvalid, ValueError) as invalid:
        raise AccessUnavailable(str(invalid)) from invalid


def mcp_authorization_server(
    settings: AuthSettings, identity: Identity, engagement: str | None,
) -> McpAuthorizationServer | None:
    """The authorization server MCP clients obtain tokens from, where this deployment serves one."""
    if not settings.serves_mcp_oauth or settings.public_origin is None:
        return None
    return McpAuthorizationServer(
        identity, issuer=settings.public_origin, engagement=engagement,
        lifetimes=OAuthLifetimes(settings.mcp_oauth_access_seconds, settings.mcp_oauth_refresh_seconds),
        admission=ClientAdmission.stated_by(settings),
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
    """Take up the set last activated, and leave system administrators a notice where it holds something back."""
    now = epoch_seconds()
    told = access.authorizer.resume(
        now=now, subjects=access.subjects_everywhere(), cells=access.grid_everywhere(),
        engagement=access.engagement,
    )
    if told is not None:
        logger.warning("%s", told)
        with access.accounts.store.writing() as change:
            change.add_notice(at=now, kind="policy-set", detail=told)


def open_decision_log(settings: AuthSettings, workspace: Path) -> SqliteDecisionLog:
    """The decision log of this deployment: a file of its own beside the identity store."""
    return SqliteDecisionLog(identity_paths(settings, workspace)[0].parent / DECISION_LOG_FILE)
