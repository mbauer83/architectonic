"""A clearance, and the assurance writer's role, is granted on the deployment only (owner, 2026-12-01).

The assurance store belongs to the deployment. A clearance role given on an engagement or a space would read
as access and reach nothing, so it is refused (422 on `role`), saying that clearance is given in every
engagement at once and that which engagements' assurance work its holder reads comes from their ordinary roles.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.default_policies import ASSURANCE_WRITER, clearance_role
from src.application.access.grants import Grant
from src.application.identity.context import IdentityRefused
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_AMBER
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts
from tests.support.identity_fixtures import NOW, account

_OFF_THE_DEPLOYMENT = [GrantScope(ENGAGEMENT), GrantScope(ENGAGEMENT, "ops"), GrantScope(None, "ops")]


@pytest.mark.parametrize("role", [clearance_role(TLP_AMBER), ASSURANCE_WRITER])
@pytest.mark.parametrize("scope", _OFF_THE_DEPLOYMENT, ids=lambda scope: scope.text or "deployment")
def test_an_assurance_role_off_the_deployment_is_refused(tmp_path: Path, role: str, scope: GrantScope) -> None:
    served = serving_accounts(tmp_path)
    ada = account(served.identity, "ada", role=None)

    with pytest.raises(IdentityRefused) as refused:
        assign_role(served.identity, Grant("account", ada.id, role, scope), actor="test", now=NOW)

    assert refused.value.code == "deployment_only_role"
    assert "in every engagement" in str(refused.value) and "ordinary roles" in str(refused.value)


def test_on_the_deployment_it_is_given(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    ada = account(served.identity, "ada", role=None)

    assign_role(served.identity, Grant("account", ada.id, clearance_role(TLP_AMBER), DEPLOYMENT_SCOPE),
                actor="test", now=NOW)


def test_over_rest_the_refusal_is_422_on_role(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    ada = account(served.identity, "ada", role=None)
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200

    answer = browser.put(
        f"/admin/api/access/engagement-roles/account/{ada.id}/{clearance_role(TLP_AMBER)}",
        headers=served.page_headers,
    )

    assert answer.status_code == 422, answer.text
    assert answer.json()["detail"]["details"]["field_errors"][0]["field"] == "role"
