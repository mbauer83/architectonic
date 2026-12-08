"""Who reviews a proposed enterprise change: the enterprise maintainer, a role given on the deployment only. [B162]

The review of what engagements propose to the enterprise repository is its own resource, below the
deployment. The role `enterprise-maintainer` reads and decides it; no ordinary role does, wherever it is
given — a writer in every engagement writes their engagements, not the enterprise's review — and being a
system administrator does not reach it either, as it does not reach the assurance store (owner, 2026-12-08:
only those with write access to the enterprise repository accept). An administrator given the role reaches it
as anyone given it does. Like a clearance, the role is given in every engagement at once: given on one
engagement or a space it would read as access and reach nothing, so it is refused.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

import pytest

from src.application.access.authorization import AccessRequest, PrincipalFacts
from src.application.access.default_policies import ADMIN, ENTERPRISE_MAINTAINER, READER, WRITER
from src.application.access.grants import Grant
from src.application.access.principal_facts import implicit_facts
from src.application.identity.context import IdentityRefused
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from src.domain.identity.principal import PrincipalId
from src.domain.operation_resource import EnterpriseReview
from src.infrastructure.access.cedar_authorizer import CedarAuthorizer
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts
from tests.support.identity_fixtures import NOW, account

_ADA = PrincipalId("usr_ada")


def _permitted(action: str, grants: Sequence[Grant] = (), *, administrator: bool = False) -> bool:
    return _answers(action, PrincipalFacts(administrator, frozenset(), tuple(grants)))


def _answers(action: str, facts: PrincipalFacts) -> bool:
    request = AccessRequest(_ADA, facts, action, action, EnterpriseReview, ENGAGEMENT)  # type: ignore[arg-type]
    return CedarAuthorizer().answer(request).permitted


def _on(role: str, scope: GrantScope = DEPLOYMENT_SCOPE) -> Grant:
    return Grant("account", _ADA, role, scope)


@pytest.mark.parametrize("action", ["read", "write"])
def test_the_maintainer_reads_and_decides_the_review(action: str) -> None:
    assert _permitted(action, [_on(ENTERPRISE_MAINTAINER)])


@pytest.mark.parametrize("action", ["read", "write"])
def test_a_system_administrator_is_held_back_from_it_as_from_the_assurance_store(action: str) -> None:
    assert not _permitted(action, administrator=True)


@pytest.mark.parametrize("action", ["read", "write"])
def test_a_system_administrator_given_the_role_reaches_it(action: str) -> None:
    assert _permitted(action, [_on(ENTERPRISE_MAINTAINER)], administrator=True)


@pytest.mark.parametrize("action", ["read", "write"])
def test_the_user_of_a_single_user_installation_reaches_it(action: str) -> None:
    """The one user is the only one who could review, and holds the reserved roles as for the assurance store."""
    assert _answers(action, implicit_facts(_ADA))


@pytest.mark.parametrize("role", [READER, WRITER, ADMIN])
@pytest.mark.parametrize("scope", [DEPLOYMENT_SCOPE, GrantScope(ENGAGEMENT)], ids=["deployment", "engagement"])
def test_no_ordinary_role_reaches_it(role: str, scope: GrantScope) -> None:
    assert not _permitted("read", [_on(role, scope)])
    assert not _permitted("write", [_on(role, scope)])


def test_nobody_without_a_role_reaches_it() -> None:
    assert not _permitted("read")


@pytest.mark.parametrize(
    "scope", [GrantScope(ENGAGEMENT), GrantScope(ENGAGEMENT, "ops"), GrantScope(None, "ops")],
    ids=lambda scope: scope.text,
)
def test_off_the_deployment_the_role_is_refused(tmp_path: Path, scope: GrantScope) -> None:
    served = serving_accounts(tmp_path)
    ada = account(served.identity, "ada", role=None)

    with pytest.raises(IdentityRefused) as refused:
        assign_role(served.identity, Grant("account", ada.id, ENTERPRISE_MAINTAINER, scope), actor="test", now=NOW)

    assert refused.value.code == "deployment_only_role"
    assert "enterprise" in str(refused.value)


def test_on_the_deployment_it_is_given(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    ada = account(served.identity, "ada", role=None)

    assign_role(served.identity, Grant("account", ada.id, ENTERPRISE_MAINTAINER, DEPLOYMENT_SCOPE), actor="t", now=NOW)
