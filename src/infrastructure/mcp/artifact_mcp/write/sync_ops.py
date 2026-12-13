"""MCP write tools: save, submit, and withdraw architecture work.

Three tools manage the git persistence lifecycle for both repositories:

  artifact_save_changes      — commit accumulated file changes (engagement or enterprise)
  artifact_submit_for_review — push the enterprise working branch for team review
  artifact_withdraw_changes  — abandon the enterprise working branch (irreversible)

These tools operate on the repositories configured via arch-workspace.yaml and
resolved at startup; no explicit repo-path arguments are required.
"""

from __future__ import annotations

from mcp.server.mcpserver import MCPServer  # type: ignore[import-not-found]

from src.infrastructure.git.credential_refusal import GitCredentialsRequired
from src.infrastructure.git.enterprise_branch_lifecycle import EnterpriseNotARepository
from src.infrastructure.mcp.execution_failure import git_credentials_refusal
from src.infrastructure.mcp.tool_annotations import (
    DESTRUCTIVE_OPEN_WORLD_WRITE,
    OPEN_WORLD_WRITE,
)
from src.infrastructure.rest.routers._served import without_server_locations


def _failed(exc: ValueError | RuntimeError | GitCredentialsRequired | EnterpriseNotARepository) -> dict[str, object]:
    """A save, submit or withdrawal that did not happen, and why."""
    match exc:
        case GitCredentialsRequired():
            return {"ok": False, "error": git_credentials_refusal(exc)}
        case _:
            return {"ok": False, "error": without_server_locations(str(exc))}


def artifact_save_changes(
    *,
    message: str,
    target: str = "engagement",
    push: bool = True,
) -> dict[str, object]:
    """Commit all accumulated architecture changes to the repository.

    target='engagement' (default) commits and optionally pushes to the engagement
    repo. target='enterprise' commits the enterprise working branch (use
    artifact_submit_for_review to push it for team review).
    push=True (default) pushes the engagement repo after committing; has no
    effect for the enterprise target.
    The commit is authored by the identity the server is configured with.
    """
    from src.infrastructure.git import enterprise_branch_lifecycle, git_work_commits
    from src.infrastructure.rest.routers.state import maybe_engagement_root, maybe_enterprise_root

    if target not in ("engagement", "enterprise"):
        return {"ok": False, "error": "target must be 'engagement' or 'enterprise'"}

    try:
        if target == "engagement":
            eng_root = maybe_engagement_root()
            if eng_root is None:
                return {"ok": False, "error": "Engagement repository is not initialised"}
            commit = git_work_commits.save_engagement_work(eng_root, message, push=push)
            return {
                "ok": True,
                "target": "engagement",
                "commit": commit,
                "pushed": push,
                "message": message,
            }
        else:
            ent_root = maybe_enterprise_root()
            if ent_root is None:
                return {"ok": False, "error": "Enterprise repository is not configured"}
            enterprise_branch_lifecycle.ensure_working_branch(ent_root)
            commit = git_work_commits.commit_enterprise_work(ent_root, message)
            return {
                "ok": True,
                "target": "enterprise",
                "commit": commit,
                "pushed": False,
                "message": message,
                "next_step": ("Use artifact_submit_for_review to push this branch for team review."),
            }
    except (ValueError, RuntimeError, GitCredentialsRequired, EnterpriseNotARepository) as exc:
        return _failed(exc)


def artifact_submit_for_review(*, dry_run: bool = True) -> dict[str, object]:
    """Push the enterprise working branch so it can be reviewed and merged by the team.

    dry_run=true (the DEFAULT) reports the branch that would be pushed and pushes nothing.
    Pass dry_run=false to actually submit.

    After submitting, create a pull request from the returned branch name in
    your version-control hosting platform (GitHub, GitLab, etc.).
    The system automatically detects when the branch is merged into main and
    updates the enterprise repository view accordingly.
    """
    from src.infrastructure.git import enterprise_branch_lifecycle
    from src.infrastructure.git.enterprise_sync_state import load as load_state
    from src.infrastructure.rest.routers.state import maybe_enterprise_root

    ent_root = maybe_enterprise_root()
    if ent_root is None:
        return {"ok": False, "error": "Enterprise repository is not configured"}

    state = load_state(ent_root)
    if state.is_pending():
        return {
            "ok": True,
            "dry_run": dry_run,
            "pushed": False,
            "already_submitted": True,
            "branch": state.branch,
            "pushed_at": state.pushed_at,
            "message": (
                "Branch was already submitted. Waiting for team review. The system will detect when it is merged."
            ),
        }
    if state.is_synced():
        return {
            "ok": False,
            "error": ("No enterprise changes to submit. Make and save some changes first, then submit for review."),
        }

    try:
        if dry_run:
            branch = enterprise_branch_lifecycle.submission_preflight(ent_root)
            return {
                "ok": True,
                "dry_run": True,
                "pushed": False,
                "branch": branch,
                "message": (
                    f"Would push enterprise branch '{branch}' to the remote for team review. "
                    "Nothing was pushed. Call again with dry_run=false to submit."
                ),
            }
        branch = enterprise_branch_lifecycle.push_enterprise_branch(ent_root)
        from src.infrastructure.git.review_link import review_url_for  # noqa: PLC0415

        review_url = review_url_for(ent_root, branch=branch)
        where = f" at {review_url}" if review_url else " in your version-control platform"
        return {
            "ok": True,
            "dry_run": False,
            "pushed": True,
            "branch": branch,
            **({"review_url": review_url} if review_url else {}),
            "message": (
                f"Enterprise changes pushed to branch '{branch}'. "
                f"Create a pull request from this branch{where} "
                "to request a team review. The system will automatically detect when it is merged."
            ),
        }
    except (ValueError, RuntimeError, GitCredentialsRequired, EnterpriseNotARepository) as exc:
        return _failed(exc)


def artifact_withdraw_changes(*, confirm: bool = False) -> dict[str, object]:
    """Permanently discard all pending enterprise changes that have not yet been merged, and take back the
    promotions among them: each original is restored in the engagement and its reference removed.

    This cannot be undone. Without confirm=True the answer names the branch and the promotions a
    withdrawal would take back, and nothing is done. Engagement repository changes are never discarded.
    """
    from src.infrastructure.enterprise_review.withdrawal import withdraw_enterprise_changes
    from src.infrastructure.rest.routers.state import maybe_enterprise_root, maybe_get_repo

    ent_root = maybe_enterprise_root()
    if ent_root is None:
        return {"ok": False, "error": "Enterprise repository is not configured"}

    try:
        dry_run = not confirm
        withdrawn = withdraw_enterprise_changes(maybe_get_repo(), ent_root, dry_run=dry_run)
        taken_back = len(withdrawn.taken_back)
        return {
            "ok": True,
            **withdrawn.row(),
            "message": (
                f"Nothing was discarded: pass confirm=True to discard branch '{withdrawn.discarded_branch}'; "
                f"withdrawing takes back {len(withdrawn.promotions_to_take_back)} promotion(s)."
                if dry_run else
                "All pending enterprise changes have been discarded"
                + (f"; {taken_back} promotion(s) taken back." if taken_back else ".")
            ),
        }
    except (ValueError, RuntimeError, GitCredentialsRequired, EnterpriseNotARepository) as exc:
        return _failed(exc)


def register(mcp: MCPServer) -> None:
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import register_mutation_tool  # noqa: PLC0415

    register_mutation_tool(
        mcp,
        artifact_save_changes,
        name="artifact_save_changes",
        title="Save Changes",
        description=(
            "Commit all accumulated architecture changes. target='engagement' (default) saves "
            "to the engagement repository and pushes to the remote (push=true is the DEFAULT; "
            "pass push=false to commit locally only). "
            "target='enterprise' commits changes to the enterprise working branch "
            "(use artifact_submit_for_review to push it for team review). "
            "The commit is authored and committed by the identity the server is configured with."
        ),
        annotations=OPEN_WORLD_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_submit_for_review,
        name="artifact_submit_for_review",
        title="Submit Enterprise Changes for Review",
        description=(
            "Push the enterprise working branch to the remote for team review. "
            "dry_run=true is the DEFAULT and pushes nothing: it reports the branch that would be "
            "pushed, having run the same checks the real submission runs. Pass dry_run=false to submit. "
            "Returns the branch name; create a pull request from it in your "
            "version-control platform. The system auto-detects when it is merged."
        ),
        annotations=OPEN_WORLD_WRITE,
        structured_output=True,
    )

    register_mutation_tool(
        mcp,
        artifact_withdraw_changes,
        name="artifact_withdraw_changes",
        title="Withdraw Enterprise Changes",
        description=(
            "Permanently discard all pending enterprise changes (requires confirm=True). "
            "Promotions among them are taken back: each original is restored in the engagement and its "
            "reference removed; the answer names each one, and anything it could not restore. "
            "Without confirm=True it names the promotions that would be taken back and does nothing. "
            "Cannot be undone."
        ),
        annotations=DESTRUCTIVE_OPEN_WORLD_WRITE,  # deletes the REMOTE review branch
        structured_output=True,
    )
