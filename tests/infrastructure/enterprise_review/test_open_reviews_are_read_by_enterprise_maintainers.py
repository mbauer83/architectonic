"""The open reviews are read over REST and MCP by an enterprise maintainer, where authority is held. [B162]

The same operation on both surfaces, under the same role check: an enterprise maintainer reads it, an
account holding only an ordinary role is refused, as is a system administrator not given the role, and a
deployment that does not serve the enterprise repository in admin mode says it reviews nothing.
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
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, out_of_the_way_of_the_limits, serving_accounts
from tests.support.change_submission_fixtures import (
    record_a_change,
    reviewer_clone,
    submit,
)
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID
from tests.support.identity_fixtures import NOW, account
from tests.support.tool_calls import called_as

_WORDING = "Wording the engagement proposes"


@pytest.fixture
def reviewing(submission_workspace, tmp_path: Path) -> dict[str, Any]:
    engagement, enterprise, repo = submission_workspace
    submit(engagement, enterprise, repo, record_a_change(engagement, repo, _WORDING))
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


def test_a_system_administrator_without_the_role_is_refused(reviewing: dict[str, Any]) -> None:
    """Held back as from the assurance store: being an administrator is not write access to the enterprise."""
    assert _browser(reviewing["served"], "sam").get("/api/reviews").status_code == 403


def test_a_deployment_without_enterprise_authority_reviews_nothing(reviewing: dict[str, Any]) -> None:
    state.init_state(reviewing["repo"], reviewing["engagement"], reviewing["reviewer"], admin_mode=False)

    answer = _browser(reviewing["served"], "mia").get("/api/reviews")

    assert answer.status_code == 409, answer.text
    assert "authority over the enterprise repository" in answer.text
    # A statement about the deployment, not the request: `not_configured`, as every route this deployment
    # does not serve answers, so a walk reads it as not served here rather than as a broken read.
    detail = answer.json()["detail"]
    assert detail["code"] == "not_configured", detail
    assert detail["details"]["capability"] == "enterprise-authority", detail


def test_mcp_answers_the_maintainer_as_rest_does(reviewing: dict[str, Any]) -> None:
    served = reviewing["served"]
    said = called_as(served, reviewing["mia"], mcp.mcp_read, "artifact_list_reviews", {}, reviewing["engagement"])

    assert json.loads(said)["isError"] is False, said
    assert ENT_ENTITY_ID in said and _WORDING in said


def test_mcp_answers_a_deployment_without_enterprise_authority_as_rest_does(reviewing: dict[str, Any]) -> None:
    """Old behaviour: the tool raised, and the caller read a tool failure with no code and no capability where
    REST answers `not_configured` naming it. Now the refusal travels in band with the same code and details."""
    state.init_state(reviewing["repo"], reviewing["engagement"], reviewing["reviewer"], admin_mode=False)
    served = reviewing["served"]

    said = json.loads(
        called_as(served, reviewing["mia"], mcp.mcp_read, "artifact_list_reviews", {}, reviewing["engagement"]),
    )

    error = said["structuredContent"]["error"]
    assert error["code"] == "not_configured", said
    assert error["details"]["capability"] == "enterprise-authority", said
    assert error["details"]["remedy"], said
    assert "authority over the enterprise repository" in error["message"], said
    rest = _browser(served, "mia").get("/api/reviews").json()["detail"]
    assert rest["details"] == error["details"], (rest, error)


def test_a_maintainer_reads_one_review_with_its_standings_and_needs(reviewing: dict[str, Any]) -> None:
    browser = _browser(reviewing["served"], "mia")
    (listed,) = browser.get("/api/reviews").json()["items"]

    answer = browser.get(f"/api/reviews/{listed['review_id']}")

    assert answer.status_code == 200, answer.text
    (change,) = answer.json()["changes"]
    assert (change["artifact_id"], change["standing"], change["needs"]) == (ENT_ENTITY_ID, "open", [])
    assert listed["counts"]["open"] == 1


def test_a_review_no_branch_holds_is_not_found(reviewing: dict[str, Any]) -> None:
    assert _browser(reviewing["served"], "mia").get("/api/reviews/no-such-review").status_code == 404


def test_one_review_is_refused_to_an_ordinary_role(reviewing: dict[str, Any]) -> None:
    review_id = _browser(reviewing["served"], "mia").get("/api/reviews").json()["items"][0]["review_id"]

    assert _browser(reviewing["served"], "wendy").get(f"/api/reviews/{review_id}").status_code == 403


def test_mcp_reads_one_review_as_rest_does(reviewing: dict[str, Any]) -> None:
    served = reviewing["served"]
    rest = _browser(served, "mia").get("/api/reviews").json()["items"][0]

    said = json.loads(called_as(
        served, reviewing["mia"], mcp.mcp_read, "artifact_read_review", {"review_id": rest["review_id"]},
        reviewing["engagement"],
    ))

    assert said["isError"] is False, said
    assert said["structuredContent"]["changes"][0]["digest"] == rest["changes"][0]["digest"]
