"""Reviews are decided over REST and MCP by an enterprise maintainer, under the same check. [B162]

The same operations on both surfaces, the same refusals: an enterprise maintainer accepts and rejects; an
ordinary role on the deployment and a system administrator without the role are refused.
"""

from __future__ import annotations

import json
from typing import Any

from src.infrastructure.mcp import mcp_artifact_server as mcp
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git
from tests.support.review_access_fixtures import browser
from tests.support.tool_calls import called_as


def _open_review(reviewing: dict[str, Any]) -> dict[str, Any]:
    signed_in = browser(reviewing["served"], "mia")
    (listed,) = signed_in.get("/api/reviews").json()["items"]
    return signed_in.get(f"/api/reviews/{listed['review_id']}").json()


def _choice(review: dict[str, Any]) -> list[dict[str, str]]:
    return [{key: change[key] for key in ("kind", "artifact_id", "digest")} for change in review["changes"]]


def test_a_maintainer_accepts_over_rest_and_main_carries_it(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)
    signed_in = browser(reviewing["served"], "mia")

    dry = signed_in.post(f"/api/reviews/{review['review_id']}/accept",
                         json={"changes": _choice(review), "dry_run": True})
    answer = signed_in.post(f"/api/reviews/{review['review_id']}/accept",
                            json={"changes": _choice(review), "note": "Agreed."})

    assert dry.status_code == 200, dry.text
    assert dry.json()["commit"] is None and dry.json()["accepted"][0]["artifact_id"] == ENT_ENTITY_ID
    assert answer.status_code == 200, answer.text
    accepted = answer.json()
    assert accepted["closed"] is True and accepted["decision_id"]
    reviewer = reviewing["reviewer"]
    assert git(reviewer, "ls-remote", "origin", "main").split()[0] == accepted["commit"]
    assert "Requested-by: mia" in git(reviewer, "log", "-1", "--format=%B", accepted["commit"])


def test_an_ordinary_role_and_an_administrator_without_the_role_cannot_decide(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)

    for login in ("wendy", "sam"):
        signed_in = browser(reviewing["served"], login)
        accept = signed_in.post(f"/api/reviews/{review['review_id']}/accept", json={"changes": _choice(review)})
        reject = signed_in.post(f"/api/reviews/{review['review_id']}/reject",
                                json={"remainder": _choice(review), "reason": "No."})
        assert (accept.status_code, reject.status_code) == (403, 403), (login, accept.text, reject.text)


def test_a_rejection_without_a_reason_is_refused_with_its_code(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)

    answer = browser(reviewing["served"], "mia").post(
        f"/api/reviews/{review['review_id']}/reject", json={"remainder": _choice(review), "reason": "   "},
    )

    assert answer.status_code == 422, answer.text
    assert answer.json()["detail"]["code"] == "reason_required"


def test_a_stale_digest_is_refused_over_rest_naming_the_change(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)
    stale = [{**one, "digest": "0000"} for one in _choice(review)]

    answer = browser(reviewing["served"], "mia").post(
        f"/api/reviews/{review['review_id']}/accept", json={"changes": stale},
    )

    assert answer.status_code == 409, answer.text
    detail = answer.json()["detail"]
    assert detail["code"] == "review_moved" and detail["details"]["concerns"][0]["artifact_id"] == ENT_ENTITY_ID


def test_mcp_rejects_as_rest_does(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)

    said = json.loads(called_as(
        reviewing["served"], reviewing["mia"], mcp.mcp_write, "artifact_reject_changes",
        {"review_id": review["review_id"], "remainder": _choice(review), "reason": "Remodelled elsewhere."},
        reviewing["engagement"],
    ))

    assert said["isError"] is False, said
    assert said["structuredContent"]["closed"] is True
    assert browser(reviewing["served"], "mia").get("/api/reviews").json()["items"] == []


def test_mcp_refuses_a_stale_digest_with_the_rest_code(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing)
    stale = [{**one, "digest": "0000"} for one in _choice(review)]

    said = json.loads(called_as(
        reviewing["served"], reviewing["mia"], mcp.mcp_write, "artifact_accept_changes",
        {"review_id": review["review_id"], "changes": stale}, reviewing["engagement"],
    ))

    assert said["structuredContent"]["error"]["code"] == "review_moved", said


def test_mcp_decisions_on_a_deployment_without_enterprise_authority_answer_not_configured(
    reviewing: dict[str, Any],
) -> None:
    """Old behaviour: the write policy refused first, as `admin_mode_required`, where REST answers `not_configured`
    naming the capability. Both decisions now refuse before anything is queued, with REST's code and details."""
    from src.infrastructure.rest.routers import state  # noqa: PLC0415

    review = _open_review(reviewing)
    state.init_state(reviewing["repo"], reviewing["engagement"], reviewing["reviewer"], admin_mode=False)
    served = reviewing["served"]
    calls = {
        "artifact_accept_changes": {"review_id": review["review_id"], "changes": _choice(review)},
        "artifact_reject_changes": {"review_id": review["review_id"], "remainder": _choice(review), "reason": "No."},
    }

    for tool, arguments in calls.items():
        said = json.loads(called_as(served, reviewing["mia"], mcp.mcp_write, tool, arguments, reviewing["engagement"]))
        error = said["structuredContent"]["error"]
        assert error["code"] == "not_configured", (tool, said)
        assert error["details"]["capability"] == "enterprise-authority", (tool, said)
    rest = browser(served, "mia").post(f"/api/reviews/{review['review_id']}/accept", json={"changes": _choice(review)})
    assert rest.status_code == 409 and rest.json()["detail"]["details"] == error["details"]
