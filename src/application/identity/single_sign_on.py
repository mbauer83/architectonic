"""Logging in through an identity provider: who the provider says is asking, as a local account.

The provider establishes identity and nothing else. The principal is a local account, linked to the
provider's (issuer, subject) pair and created on the first login; policies and role assignments never see
the provider.

**Linking is by subject, never by name or address.** A provider account whose e-mail address or user name
matches an existing local account is not that account: adopting it would let whoever controls a name at
the provider take over a local account, a system administrator's included. A name already taken locally is left
alone and the new account is named after the provider as well.

**Groups.** A configured claim lists the user's groups at the provider, and a mapping names the local
group each one puts the account in. At every login the account's provider-sourced memberships are made to
equal what the claim says now, so leaving a group at the provider ends the membership at the next login.
Memberships an administrator made here are never touched. A group that makes its members system administrators
is entered through the provider only where the deployment said so.
"""

from __future__ import annotations

import hashlib
import logging
from collections.abc import Mapping
from dataclasses import dataclass, replace
from urllib.parse import urlsplit

from src.application.identity.accounts import address_of_another, record
from src.application.identity.address_conflicts import follow_the_providers_address
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityChange
from src.application.identity.records import DEPLOYMENT, SYSTEM_ADMINISTRATOR, Account, Group, Membership
from src.application.identity.sessions import LoggedIn, open_session
from src.application.identity.system_administrators import owner_assignment, system_administrators
from src.domain.identity.principal import PrincipalId, new_principal_id

logger = logging.getLogger(__name__)
#: Who changes the memberships a provider's groups claim decides, in the change history.
_PROVIDER = "identity-provider"

_NAME_LIMIT = 200


@dataclass(frozen=True, slots=True)
class ProviderIdentity:
    """What a validated ID token says: who, and which of the provider's groups they are in."""

    issuer: str
    subject: str
    username: str | None = None
    email: str | None = None
    name: str | None = None
    groups: frozenset[str] = frozenset()


@dataclass(frozen=True, slots=True)
class GroupMapping:
    #: A group at the provider → the name of a local group.
    local_group_of: Mapping[str, str]
    #: The engagement whose groups a name may also mean, beside the deployment's.
    engagement: str | None = None
    may_grant_system_administration: bool = False


def _free_login(change: IdentityChange, who: ProviderIdentity) -> str:
    """A login name for a new account: the provider's, unless a local account already has it."""
    wanted = (who.username or who.email or who.subject).strip()[:_NAME_LIMIT] or who.subject
    if change.account_by_login(wanted) is None:
        return wanted
    qualified = f"{wanted}@{urlsplit(who.issuer).hostname or 'provider'}"
    if change.account_by_login(qualified) is None:
        return qualified
    return f"{qualified}#{hashlib.sha256(who.subject.encode()).hexdigest()[:8]}"


def _account(identity: Identity, change: IdentityChange, who: ProviderIdentity, now: int) -> Account:
    """The local account of the provider's subject: the linked one, or a new one linked now."""
    linked = change.account_of_external(who.issuer, who.subject)
    if linked is not None:
        account = change.account(linked)
        if account is None or not account.usable_at(now):
            raise IdentityRefused("unknown_account", "This account cannot log in now.")
        # An address the provider now says is another account's here is not taken over: it stays as it was,
        # and the conflict is made visible (`address_conflicts`).
        email = follow_the_providers_address(identity, change, account, who.email, now)
        described = replace(account, display_name=who.name or account.display_name, email=email)
        if described != account:
            change.replace_account(described)
        return described
    if address_of_another(change, who.email):
        raise IdentityRefused(
            "email_taken", "Your e-mail address is another account's here. Ask an administrator to sort it out.",
        )
    account = Account(
        id=new_principal_id(), login=_free_login(change, who), display_name=who.name, email=who.email,
        password_hash=None, state="active", created_at=now,
    )
    change.insert_account(account)
    change.link_external(who.issuer, who.subject, account.id, now)
    return account


def _makes_owners(change: IdentityChange, group: Group) -> bool:
    return any(
        assignment.subject_kind == "group" and assignment.subject_id == group.id
        and assignment.role == SYSTEM_ADMINISTRATOR and assignment.resource == DEPLOYMENT
        for assignment in change.assignments()
    )


def _wanted_groups(change: IdentityChange, who: ProviderIdentity, mapping: GroupMapping) -> set[str]:
    names = {mapping.local_group_of[group] for group in who.groups if group in mapping.local_group_of}
    wanted = set()
    for group in change.groups():
        if group.name not in names or group.engagement not in (None, mapping.engagement):
            continue
        if _makes_owners(change, group) and not mapping.may_grant_system_administration:
            logger.warning(
                "Single sign-on: group %r makes its members system administrators and "
                "auth.oidc_may_grant_system_administration is "
                "off, so the provider's claim does not put anyone in it.", group.name,
            )
            continue
        wanted.add(group.id)
    return wanted


def _is_the_last_owner_through(change: IdentityChange, account_id: PrincipalId, group_id: str, now: int) -> bool:
    """Whether the account is the deployment's only system administrator and is one through this group alone.

    Asked before the membership is removed, not found out after: this runs inside one change with the
    login, and a removal undone by refusing the whole change would refuse the login with it."""
    group = change.group(group_id)
    if group is None or not _makes_owners(change, group) or system_administrators(change, now) != {account_id}:
        return False
    direct = owner_assignment(account_id)
    return not any(
        (held.subject_kind, held.subject_id, held.role, held.resource)
        == (direct.subject_kind, direct.subject_id, direct.role, direct.resource) and held.holds_at(now)
        for held in change.assignments()
    )


def _follow_the_claim(
    identity: Identity, change: IdentityChange, account_id: PrincipalId, wanted: set[str], now: int,
) -> None:
    """Make the account's provider-sourced memberships equal `wanted`; local ones stay as they are."""
    held = {membership.group_id: membership for membership in change.memberships_of(account_id)}
    for group_id, membership in held.items():
        if membership.source != "provider" or group_id in wanted:
            continue
        if _is_the_last_owner_through(change, account_id, group_id, now):
            # The provider no longer lists the group, and it is what makes this account the last system administrator.
            # A deployment keeps one; another system administrator takes this one out.
            logger.warning("Single sign-on: kept the last system administrator in group %s.", group_id)
            continue
        change.remove_membership(group_id, account_id)
        record(identity, change, now, "membership-removed", {"group": group_id, "account": account_id, "by": _PROVIDER})
    for group_id in wanted - held.keys():
        change.put_membership(Membership(group_id, account_id, source="provider"))
        record(identity, change, now, "membership-added", {"group": group_id, "account": account_id, "by": _PROVIDER})


def sign_in(identity: Identity, who: ProviderIdentity, mapping: GroupMapping, *, now: int) -> LoggedIn:
    """A session for the local account of `who`. Raises `IdentityRefused` where that account may not log in."""
    with identity.store.writing() as change:
        account = _account(identity, change, who, now)
        _follow_the_claim(identity, change, account.id, _wanted_groups(change, who, mapping), now)
        return open_session(identity, change, account.id, now)
