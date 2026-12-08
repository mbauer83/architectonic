"""The open reviews are read over REST and MCP by an enterprise maintainer, where authority is held. [B162]

The same operation on both surfaces, under the same role check: an enterprise maintainer reads it, an
account holding only an ordinary role is refused, and a deployment that does not serve the enterprise
repository in admin mode says it reviews nothing.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import ENTERPRISE_MAINTAINER, WRITER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state
from tests.infrastructure.enterprise_review.test_an_open_review_shows_each_change_before_and_after import (
    _reviewer_clone,
)
from tests.infrastructure.write.test_submitting_a_change_puts_it_in_front_of_a_reviewer import (
    _record_a_change,
    _submit,
    workspace,  # noqa: F401 — the fixture, by name
)
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID
from tests.support.identity_fixtures import NOW, account
from tests.support.tool_calls import called_as

_WORDING = "Wording the engagement proposes"


@pytest.fixture
def reviewing(workspace, tmp_path: Path) -> dict[str, Any]:  # noqa: F811
    engagement, enterprise, repo = workspace
    _submit(engagement, enterprise, repo, _record_a_change(engagement, repo, _WORDING))
    reviewer = _reviewer_clone(enterprise, tmp_path)
    served = out_of_the_way_of_the_limits(serving_accounts(tmp_path / "accounts"))
    maintainer = account(served.identity, "mia", role=None)
    assign_role(served.identity, Grant("account", maintainer.id, ENTERPRISE_MAINTAINER, DEPLOYMENT_SCOPE),
                actor="test", now=NOW)
    wendy = account(served.identity, "wendy", role=None)
    assign_role(served.identity, Grant("account", wendy.id, WRITER, DEPLOYMENT_SCOPE), actor="test", now=NOW)
    minted = mint_token(
        served.identity, maintainer.id, name="agent",
        scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=False), now=NOW,
    )
    state.init_state(repo, engagement, reviewer, admin_mode=True)
    return {
        "served": served, "engagement": engagement, "repo": repo, "reviewer": reviewer,
        "mia": principal_of_token(served.identity, minted.text, source=None, now=NOW),
    }


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def test_a_maintainer_reads_the_open_reviews_over_rest(reviewing: dict[str, Any]) -> None:
    answer = _browser(reviewing["served"], "mia").get("/api/reviews")

    assert answer.status_code == 200, answer.text
    (review,) = answer.json()["items"]
    (change,) = review["changes"]
    assert change["artifact_id"] == ENT_ENTITY_ID
    assert {"field": "summary", "after": _WORDING} | {"before": change["fields"][0]["before"]} in change["fields"]


def test_an_ordinary_role_on_the_deployment_is_refused(reviewing: dict[str, Any]) -> None:
    assert _browser(reviewing["served"], "wendy").get("/api/reviews").status_code == 403


def test_a_deployment_without_enterprise_authority_reviews_nothing(reviewing: dict[str, Any]) -> None:
    state.init_state(reviewing["repo"], reviewing["engagement"], reviewing["reviewer"], admin_mode=False)

    answer = _browser(reviewing["served"], "mia").get("/api/reviews")

    assert answer.status_code == 409, answer.text
    assert "authority over the enterprise repository" in answer.text


def test_mcp_answers_the_maintainer_as_rest_does(reviewing: dict[str, Any]) -> None:
    served = reviewing["served"]
    said = called_as(served, reviewing["mia"], mcp.mcp_read, "artifact_list_reviews", {}, reviewing["engagement"])

    assert json.loads(said)["isError"] is False, said
    assert ENT_ENTITY_ID in said and _WORDING in said
