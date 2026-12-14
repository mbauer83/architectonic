"""Enterprise half of the git-sync component: the branch-review state machine.

Split from git_sync.py purely along the engagement/enterprise seam — these
functions are GitSyncManager internals and use its low-level git helpers, the
same way git_sync_m4 receives them.

  synced      : fetch + ff-only pull (checkout is always clean on main)
  accumulating: fetch; emits sync_enterprise_diverged if origin/main moved, and
                auto-transitions to main when the working branch was pushed and
                merged outside the submit flow (real commits + clean tree +
                empty content diff against origin/main)
  pending     : fetch + content-diff; auto-transitions to main on merge detection
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from pathlib import Path

from src.infrastructure.git import enterprise_sync_state
from src.infrastructure.git.fetch_attempts import FetchDeferred, Fetched, FetchFailed
from src.infrastructure.git.git_repository_state import content_is_upstream
from src.infrastructure.git.git_sync import (
    _AUTO_UNBLOCK_S,
    _PULL_TIMEOUT_S,
    GitSyncManager,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ReconcileOutcome:
    """Result of grounding the recorded state against git reality.

    Only ``completed=True`` (the poll reached a coherent, fully grounded state)
    may clear a previously persisted health block.
    """

    lifecycle: enterprise_sync_state.EnterpriseSyncState
    health: enterprise_sync_state.SyncHealthRecord | None
    completed: bool


def _close_changes_the_fetch_may_have_brought_in() -> None:
    """Close proposed changes the fetch just brought in, if any.

    Here rather than only at startup because this is the moment the enterprise repository moves while
    the process is running: a reviewer merges a change, the next poll fetches it, and until the sweep
    runs the author still sees their own accepted work as pending — and a rebase would report it as a
    conflict against itself.

    Every failure is swallowed and logged. This is a background poll whose job is to keep sync state
    truthful; a sweep fault must not make the poll look like a sync failure, which would block writes
    on a health record about something else entirely.
    """
    from src.infrastructure.rest.routers.state import maybe_get_repo  # noqa: PLC0415
    from src.infrastructure.write.artifact_write.integration_cleanup import (  # noqa: PLC0415
        close_integrated_changes,
    )

    repo = maybe_get_repo()
    if repo is None:
        return
    try:
        close_integrated_changes(repo)
    except Exception:  # noqa: BLE001 — a poll must not fail over a sweep
        logger.exception("Could not sweep integrated changes after fetch")


def _compact_review_decisions_when_due() -> None:
    """On a deployment that can carry out reviews, compact the review decisions once a day
    (`decision_compaction`). Never fatal, for the reason the sweep above gives."""
    from src.infrastructure.enterprise_review.authority import (  # noqa: PLC0415
        ReviewNotPossibleHere,
        reviewed_repository,
    )
    from src.infrastructure.enterprise_review.decision_compaction import compact_when_due  # noqa: PLC0415

    try:
        compact_when_due(reviewed_repository())
    except ReviewNotPossibleHere:
        return
    except Exception:  # noqa: BLE001 — a poll must not fail over a compaction
        logger.exception("Could not compact the review decisions after fetch")


async def sync_enterprise(sync: GitSyncManager, root: Path) -> None:
    if not await sync._is_git_repo(root):
        return
    match await sync._fetch_origin(root):
        case FetchFailed(reason=reason):
            await sync._record_sync_blocked(
                root, "fetch_failed", f"git fetch from origin failed — {reason}"
            )
            return
        case FetchDeferred():
            # The failure that earned the deferral was recorded when it happened, and it still holds:
            # a poll that did not attempt anything has nothing to add to it.
            return
        case Fetched():
            pass

    _close_changes_the_fetch_may_have_brought_in()
    _compact_review_decisions_when_due()

    outcome = await reconcile_state(sync, root)
    state = outcome.lifecycle
    handled_cleanly = True
    if state.is_synced():
        handled_cleanly = await ent_on_main(sync, root)
    elif state.is_accumulating():
        await ent_accumulating(sync, root, state)
    elif state.is_pending():
        await ent_pending(sync, root, state)
    if handled_cleanly and outcome.completed:
        await sync._clear_sync_health(root)
    elif _persisted_reason(root) == "fetch_failed":
        # The fetch above just succeeded, so a persisted `fetch_failed` is reporting something that
        # is no longer true — and it is the one reason this poll can disprove on its own.
        #
        # Clearing only on `completed` is right for the reasons *reconcile* records, since those are
        # claims about a state this poll did not manage to ground. It is wrong for this one: a poll
        # whose fetch succeeds but whose reconcile stops short (a detached HEAD, an unreadable ref)
        # left one transient network stall visible across every later healthy poll, with nothing in
        # the record to say the network had recovered hours earlier.
        await sync._clear_sync_health(root)


def _persisted_reason(root: Path) -> str | None:
    """The health reason on disk *now* — deliberately re-read rather than taken from the outcome.

    `ReconcileOutcome.health` is a snapshot of the state as reconcile found it, and reconcile may
    have recorded a different reason since (`diverged`, say). Deciding from the stale copy would
    clear a block this poll had just legitimately raised.
    """
    health = enterprise_sync_state.load(root).health
    return health.reason if health is not None else None


def _outcome(
    state: enterprise_sync_state.EnterpriseSyncState, *, completed: bool
) -> ReconcileOutcome:
    return ReconcileOutcome(lifecycle=state, health=state.health, completed=completed)


async def reconcile_state(sync: GitSyncManager, root: Path) -> ReconcileOutcome:
    """Repair the recorded state when git reality disagrees — git wins, every poll.

    The state file is a cache of intent, and it drifts whenever branches are
    switched, merged, or deleted outside the save/submit flow. Handling a stale
    record as truth mis-dispatches the state machine, so each poll re-grounds it:
    adopt the branch that is actually checked out, finish an externally completed
    merge, or fall back to SYNCED when the recorded branch no longer exists.
    """
    state = enterprise_sync_state.load(root)
    rc, out, _ = await sync._git(root, "rev-parse", "--abbrev-ref", "HEAD")
    head = out.strip()
    if rc != 0 or head == "HEAD":  # unreadable or detached HEAD: nothing safe to repair
        return _outcome(state, completed=False)

    if state.is_synced():
        if head == "main":
            return _outcome(state, completed=True)
        transition = enterprise_sync_state.replace_lifecycle(root, status="accumulating", branch=head)
        logger.warning("enterprise checkout is on %s with no recorded state — adopted as accumulating", head)
        return _outcome(transition.current, completed=True)

    if head == state.branch:
        return _outcome(state, completed=True)

    if head != "main":  # on a different working branch than recorded: adopt it
        transition = enterprise_sync_state.replace_lifecycle(
            root,
            status=state.status,
            branch=head,
            branch_tip=state.branch_tip,
            pushed_at=state.pushed_at,
            commits_behind=state.commits_behind,
        )
        logger.warning("enterprise state recorded branch %s but %s is checked out — adopted", state.branch, head)
        return _outcome(transition.current, completed=True)

    branch = state.branch
    branch_exists = (
        branch is not None
        and (await sync._git(root, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}"))[0] == 0
    )
    if branch is None or not branch_exists:
        transition = enterprise_sync_state.clear_lifecycle(root)
        logger.warning("enterprise state recorded missing branch %s — reset to synced", branch)
        return _outcome(transition.current, completed=True)

    # Off the loop: the question is a synchronous `git diff` owned by `git_repository_state`, and
    # asking it there rather than spelling the diff again is what keeps this and the retirement
    # that deletes the remote branch agreeing about what "merged" means.
    if await asyncio.to_thread(content_is_upstream, root, branch):  # finish the cleanup
        await sync._git(root, "branch", "-D", branch)
        transition = enterprise_sync_state.clear_lifecycle(root)
        logger.info("enterprise working branch %s was merged externally — cleaned up", branch)
        return _outcome(transition.current, completed=True)

    await sync._record_sync_blocked(
        root,
        "diverged",
        f"checkout is on main but working branch {state.branch} still holds unmerged work — "
        "switch back to the branch or resolve it manually",
    )
    return _outcome(enterprise_sync_state.load(root), completed=False)


async def ent_on_main(sync: GitSyncManager, root: Path) -> bool:
    """Returns True when the poll assessed the remote relationship cleanly (a dirty
    tree or a read-only gate merely SKIPS the pull — that is lifecycle state, never
    a health fault, so the orchestrator may still clear a prior block)."""
    from src.infrastructure.rest.routers.events import event_bus
    from src.infrastructure.workspace.mutation_gate import get_workspace_gate

    upstream = await sync._upstream_ref(root)
    if upstream is None:
        await sync._record_sync_blocked(
            root,
            "upstream_missing",
            "no upstream tracking for the checked-out branch — the repository was not cloned "
            "from origin (likely an unrelated local init). Re-clone it so sync can fast-forward.",
        )
        return False
    behind = await sync._rev_count(root, f"HEAD..{upstream}")
    ahead = await sync._rev_count(root, f"{upstream}..HEAD")
    if behind is None or ahead is None:
        await sync._record_sync_blocked(root, "sync_state_unknown", f"could not compute sync state against {upstream}")
        return False
    if ahead > 0:
        await sync._record_sync_blocked(
            root,
            "diverged",
            f"local branch is {ahead} commit(s) ahead of {upstream} — the enterprise mirror has "
            "diverged (unpublished commits). Investigate before sync can resume.",
        )
        return False
    if behind == 0:
        return True
    if not await sync._is_clean(root):
        # Dirty tree is lifecycle/working-tree state — notify, never record health.
        await sync._notify_sync_blocked(root, "local working tree has uncommitted changes — pull skipped")
        return True

    gate = get_workspace_gate()
    if gate.block_reason == "read_only":
        return True

    rc, head_out, _ = await sync._git(root, "rev-parse", "HEAD")
    old_sha = head_out.strip()
    rc, branch_out, _ = await sync._git(root, "rev-parse", "--abbrev-ref", "HEAD")
    branch = branch_out.strip()
    rc, new_sha_out, _ = await sync._git(root, "rev-parse", upstream)
    new_sha = new_sha_out.strip()

    from src.infrastructure.git.git_sync_m4 import add_detached_worktree, run_m4_pull  # noqa: PLC0415

    await event_bus.publish({"type": "sync_pull_started", "behind": behind}, repository=root)
    try:
        with gate.blocking_writes("sync_in_progress"):
            worktree_path = await add_detached_worktree(sync._git, root, new_sha, timeout=_PULL_TIMEOUT_S)
            try:
                run_m4_pull(root, worktree_path, branch=branch, old_sha=old_sha, new_sha=new_sha, gate=gate)
            finally:
                await sync._git(root, "worktree", "remove", "--force", str(worktree_path))
            await sync._git(root, "reset", "--mixed", "HEAD")
    except Exception as exc:
        from src.infrastructure.rest.routers.events import event_bus as _bus  # noqa: PLC0415
        await _bus.publish(
            {"type": "sync_pull_failed", "error": str(exc), "auto_unblock_in_seconds": int(_AUTO_UNBLOCK_S)},
            repository=root,
        )
        asyncio.create_task(sync._auto_unblock(root, _AUTO_UNBLOCK_S, False))
        return False  # transient pull failure: no typed reason, but never clear prior health

    await event_bus.publish({"type": "sync_pull_completed", "commits_pulled": behind}, repository=root)
    await sync._notify_changed(root)
    return True


async def ent_accumulating(
    sync: GitSyncManager,
    root: Path,
    state: enterprise_sync_state.EnterpriseSyncState,
) -> None:
    from src.infrastructure.rest.routers.events import event_bus

    behind = await sync._count(root, "HEAD..origin/main")
    if behind != state.commits_behind:
        enterprise_sync_state.record_commits_behind(root, behind)
    if behind == 0:
        return
    if await merged_without_submit(sync, root):
        await ent_switch_to_main(sync, root, state)
        return
    await event_bus.publish({"type": "sync_enterprise_diverged", "commits_behind": behind}, repository=root)


async def merged_without_submit(sync: GitSyncManager, root: Path) -> bool:
    """Detect a working branch that was pushed and merged without going through submit.

    The branch must carry real commits (a fresh branch trivially matches
    origin/main), the tree must be clean (switching to main must not touch
    unsaved work), and the branch content must be contained in origin/main.
    """
    ahead_of_main = await sync._rev_count(root, "main..HEAD")
    if not ahead_of_main:
        return False
    if not await sync._is_clean(root):
        return False
    return await promotion_merged(sync, root)


async def ent_pending(
    sync: GitSyncManager,
    root: Path,
    state: enterprise_sync_state.EnterpriseSyncState,
) -> None:
    behind = await sync._count(root, "HEAD..origin/main")
    if behind != state.commits_behind:
        enterprise_sync_state.record_commits_behind(root, behind)

    if not (await promotion_merged(sync, root) or await asyncio.to_thread(review_closed_by_rejection, root, state)):
        return
    await ent_switch_to_main(sync, root, state)


def review_closed_by_rejection(root: Path, state: enterprise_sync_state.EnterpriseSyncState) -> bool:
    """Whether the submitted branch's review was closed by a rejection of the tip this deployment submitted.

    `main` then never carries the whole branch, so waiting for it (`promotion_merged`) waited for good: what was
    accepted is on `main`, and what was rejected is the engagement's notice, taken back from the decided tip. A
    rejection of an earlier tip says nothing about a resubmission."""
    from src.infrastructure.enterprise_review.decision_records import rejected_at  # noqa: PLC0415
    from src.infrastructure.enterprise_review.reviews import review_id_of  # noqa: PLC0415

    if not state.branch or not state.branch_tip:
        return False
    return rejected_at(root, review_id_of(state.branch), state.branch_tip)


async def promotion_merged(sync: GitSyncManager, root: Path) -> bool:
    """Merged means: origin/main already contains the branch's model/docs/diagram content."""
    return await asyncio.to_thread(content_is_upstream, root, "HEAD")


async def ent_switch_to_main(
    sync: GitSyncManager,
    root: Path,
    state: enterprise_sync_state.EnterpriseSyncState,
) -> None:
    from src.infrastructure.rest.routers.events import event_bus
    from src.infrastructure.workspace.write_block_manager import block_repo, unblock_repo

    block_repo(root)
    await event_bus.publish({"type": "sync_enterprise_merging"}, repository=root)
    try:
        rc, _, err = await sync._git(root, "checkout", "main", timeout=_PULL_TIMEOUT_S)
        if rc == 0:
            rc, _, err = await sync._ask_origin(root, "pull", "--ff-only", timeout=_PULL_TIMEOUT_S)
        if rc != 0:
            raise RuntimeError(err.strip() or "git error")
        if state.branch:
            await sync._git(root, "branch", "-D", state.branch)
        enterprise_sync_state.clear_lifecycle(root)
        unblock_repo(root)
        await event_bus.publish({"type": "sync_enterprise_merged"}, repository=root)
        await sync._notify_changed(root)
    except Exception as exc:
        logger.exception("enterprise merge transition failed for %s", root)
        unblock_repo(root)
        await event_bus.publish({"type": "sync_enterprise_merge_failed", "error": str(exc)}, repository=root)
