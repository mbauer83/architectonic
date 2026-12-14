"""An ordinary deployment, serving accounts, whose enterprise clone has a remote, with one review open.

`mia` holds `enterprise-maintainer`; `sam` is a system administrator without it; `wendy` writes the engagement
on the deployment. The review is a submitted change to a promoted requirement.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ENTERPRISE_MAINTAINER, WRITER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.rest.routers import state
from src.infrastructure.write import mutation_executor_registry
from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.change_submission_fixtures import record_a_change, reviewer_clone, submit
from tests.support.identity_fixtures import NOW, account

WORDING = "Wording the engagement proposes"


@pytest.fixture
def reviewing(submission_workspace, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    engagement, enterprise, repo = submission_workspace
    submit(engagement, enterprise, repo, record_a_change(engagement, repo, WORDING))
    reviewer = reviewer_clone(enterprise, tmp_path)
    served = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts"))
    maintainer = account(served.identity, "mia", role=None)
    assign_role(served.identity, Grant("account", maintainer.id, ENTERPRISE_MAINTAINER, DEPLOYMENT_SCOPE),
                actor="test", now=NOW)
    account(served.identity, "sam", administrator=True, role=None)
    wendy = account(served.identity, "wendy", role=None)
    assign_role(served.identity, Grant("account", wendy.id, WRITER, DEPLOYMENT_SCOPE), actor="test", now=NOW)
    minted = mint_token(
        served.identity, maintainer.id, name="agent",
        scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=True), now=NOW,
    )
    # Not in admin mode: a review is the role's to decide, and this deployment can carry it out (`authority`).
    state.init_state(repo, engagement, reviewer, admin_mode=False)
    # Attributed as the backend attributes each job: by the deployment's accounts (`arch_backend`).
    monkeypatch.setattr(mutation_executor_registry, "_installed_executor", build_workspace_mutation_executor(
        mutation_executor_registry._DynamicWorkspaceSnapshots(), attribution=served.access.attribution_of,
    ))
    return {
        "served": served, "engagement": engagement, "repo": repo, "reviewer": reviewer,
        "mia": principal_of_token(served.identity, minted.text, source=None, now=NOW),
    }


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser




def browser(served: ServedAccounts, login: str) -> Any:
    """`login` signed in, as this deployment's own page is: a changing request carries its headers."""
    signed_in = served.client()
    assert served.log_in(signed_in, login).status_code == 200
    signed_in.headers.update(served.page_headers)
    return signed_in
