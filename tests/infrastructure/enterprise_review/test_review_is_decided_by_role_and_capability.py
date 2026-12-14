"""A review is decided by role and carried out where the deployment can: never by `--admin-mode`. [0.14.0 u27]

Old behaviour: every review operation was refused unless the backend ran with `--admin-mode`, a deployment flag
that authorised a person and duplicated the `enterprise-maintainer` role. A maintainer on an ordinary deployment
read "This deployment holds no authority over the enterprise repository" and could review nothing.

Now **authorization** is the role's, through the policy engine, and **capability** is the deployment's: an
enterprise repository mounted, a git clone, with an `origin` remote to push the decision to. Missing capability
is refused as `not_configured`, naming exactly what is missing and how to provide it, on REST and MCP alike, and
`/admin/api/server-info` says the same so the GUI offers Reviews only where they can be carried out.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state
from tests.support.git_workflow_fixtures import ENT_ENTITY_ID, git
from tests.support.review_access_fixtures import browser
from tests.support.tool_calls import called_as


def _open_review(served: Any) -> dict[str, Any]:
    signed_in = browser(served, "mia")
    listed = signed_in.get("/api/reviews")
    assert listed.status_code == 200, listed.text
    (row,) = listed.json()["items"]
    return signed_in.get(f"/api/reviews/{row['review_id']}").json()


def _choice(review: dict[str, Any]) -> list[dict[str, str]]:
    return [{key: change[key] for key in ("kind", "artifact_id", "digest")} for change in review["changes"]]


def test_a_maintainer_reviews_on_a_deployment_not_in_admin_mode(reviewing: dict[str, Any]) -> None:
    served = reviewing["served"]
    assert not state.is_admin_mode()
    review = _open_review(served)

    accepted = browser(served, "mia").post(
        f"/api/reviews/{review['review_id']}/accept", json={"changes": _choice(review), "note": "Agreed."},
    )

    assert accepted.status_code == 200, accepted.text
    assert accepted.json()["accepted"][0]["artifact_id"] == ENT_ENTITY_ID
    assert git(reviewing["reviewer"], "ls-remote", "origin", "main").split()[0] == accepted.json()["commit"]


def test_a_maintainer_rejects_over_mcp_on_a_deployment_not_in_admin_mode(reviewing: dict[str, Any]) -> None:
    review = _open_review(reviewing["served"])

    said = json.loads(called_as(
        reviewing["served"], reviewing["mia"], mcp.mcp_write, "artifact_reject_changes",
        {"review_id": review["review_id"], "remainder": _choice(review), "reason": "Not this wording."},
        reviewing["engagement"],
    ))

    assert said["isError"] is False, said
    assert said["structuredContent"].get("error") is None, said


def test_a_role_without_enterprise_maintainer_is_refused_by_the_policy(reviewing: dict[str, Any]) -> None:
    served = reviewing["served"]
    review = _open_review(served)

    for login in ("wendy", "sam"):
        signed_in = browser(served, login)
        assert signed_in.get("/api/reviews").status_code == 403, login
        accept = signed_in.post(f"/api/reviews/{review['review_id']}/accept", json={"changes": _choice(review)})
        assert accept.status_code == 403, (login, accept.text)


#: A well-formed choice, which the refusal comes before reading.
_ANY_CHANGE = [{"kind": "entity", "artifact_id": ENT_ENTITY_ID, "digest": "0" * 16}]


def _refused_everywhere(reviewing: dict[str, Any], capability: str) -> None:
    """REST and MCP refuse a maintainer with `not_configured` naming `capability`, with the same details, and
    `server-info` names it too."""
    served = reviewing["served"]
    signed_in = browser(served, "mia")

    rest = signed_in.get("/api/reviews")
    assert rest.status_code == 409, rest.text
    detail = rest.json()["detail"]
    assert detail["code"] == "not_configured", detail
    assert detail["details"]["capability"] == capability, detail
    assert "admin" not in rest.text.lower(), rest.text
    decide = signed_in.post("/api/reviews/20261208-091402/accept", json={"changes": _ANY_CHANGE})
    assert decide.status_code == 409 and decide.json()["detail"]["details"] == detail["details"], decide.text

    for mount, tool, arguments in (
        (mcp.mcp_read, "artifact_list_reviews", {}),
        (mcp.mcp_write, "artifact_reject_changes",
         {"review_id": "20261208-091402", "remainder": _ANY_CHANGE, "reason": "x"}),
    ):
        said = json.loads(called_as(served, reviewing["mia"], mount, tool, arguments, reviewing["engagement"]))
        error = said["structuredContent"]["error"]
        assert error["code"] == "not_configured", (tool, said)
        assert error["details"] == detail["details"], (tool, said)

    info = signed_in.get("/admin/api/server-info").json()["review_capability_missing"]
    assert info["capability"] == capability and info["remedy"] == detail["details"]["remedy"], info


def test_a_holder_on_a_clone_without_a_remote_is_told_to_add_it(reviewing: dict[str, Any]) -> None:
    git(reviewing["reviewer"], "remote", "remove", "origin")

    _refused_everywhere(reviewing, "enterprise-remote")


def test_a_holder_where_the_enterprise_repository_is_not_a_clone_is_told_to_clone_it(
    reviewing: dict[str, Any], tmp_path: Path,
) -> None:
    plain = tmp_path / "not-a-clone"
    plain.mkdir()
    state.init_state(reviewing["repo"], reviewing["engagement"], plain, admin_mode=False)

    _refused_everywhere(reviewing, "enterprise-clone")


def test_a_holder_where_no_enterprise_repository_is_mounted_is_told_to_mount_one(reviewing: dict[str, Any]) -> None:
    state.init_state(reviewing["repo"], reviewing["engagement"], None, admin_mode=False)

    _refused_everywhere(reviewing, "enterprise-mount")


def test_server_info_says_nothing_is_missing_where_reviews_can_be_carried_out(reviewing: dict[str, Any]) -> None:
    info = browser(reviewing["served"], "wendy").get("/admin/api/server-info")

    assert info.status_code == 200, info.text
    assert info.json()["review_capability_missing"] is None


def test_admin_mode_alone_does_not_supply_a_missing_capability(reviewing: dict[str, Any]) -> None:
    """The flag states nothing about the clone: an admin-mode deployment without a remote is refused the same."""
    from src.infrastructure.enterprise_review.authority import missing_review_capability  # noqa: PLC0415

    git(reviewing["reviewer"], "remote", "remove", "origin")
    state.init_state(reviewing["repo"], reviewing["engagement"], reviewing["reviewer"], admin_mode=True)

    assert missing_review_capability(reviewing["reviewer"]) is not None
    _refused_everywhere(reviewing, "enterprise-remote")
