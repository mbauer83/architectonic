"""What a git repository currently says about itself — read-only questions, no side effects.

Separated from the operations that *change* a repository because these are what a status read, a
preflight and a reconciliation all consult, and none of them should have to import a module that can
also push. Grouped rather than scattered so "is this branch ahead" has one answer.

Two functions did not come across in the split. `commits_behind_main` had no caller. Neither did
`promotion_merged_into_main`, and it answered a question `git_sync_enterprise.promotion_merged`
already answers for the caller that actually asks it — the same content diff, reached through the
sync manager rather than a fresh subprocess. Moving a dead second reading of "has this been merged"
into a new module would have been the split laundering it.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.infrastructure.git._git_command import (
    CONTENT_PATHSPEC,
    UNCOMMITTED_CONTENT_QUERY,
    ask_origin,
    run_repo_git,
)
from src.infrastructure.git._git_command import (
    UNCOMMITTED_AUTHORED_CONTENT_QUERY as UNCOMMITTED_AUTHORED_CONTENT_QUERY,  # asked by arch-init
)
from src.infrastructure.git.index_lock import index_lock

#: What an enterprise working branch is opened from and merged back into. Spelled here because two
#: questions need it — how far behind a branch is, and what a rebase re-applies onto — and a second
#: spelling of the upstream is a second place to be wrong about which branch review happens against.
UPSTREAM_BRANCH = "main"
UPSTREAM_REF = f"origin/{UPSTREAM_BRANCH}"


def current_branch(repo: Path) -> str | None:
    rc, out, _ = run_repo_git(repo, "rev-parse", "--abbrev-ref", "HEAD")
    return out if rc == 0 and out not in ("", "HEAD") else None


def current_commit(repo: Path) -> str | None:
    rc, out, _ = run_repo_git(repo, "rev-parse", "HEAD")
    return out if rc == 0 else None


def is_repository_top_level(path: Path) -> bool:
    """True when *path* is the top level of its own git repository — not a directory inside another.

    The difference decides whose history a commit lands in. A deployment's engagement clone is its own
    repository; in a development checkout the engagement directory sits inside the product's, and a
    commit made "for" the engagement there would be a commit in somebody else's project.
    """
    rc, out, _ = run_repo_git(path, "rev-parse", "--show-toplevel")
    return rc == 0 and Path(out.strip()).resolve() == path.resolve()


def commit_obstacle(repo: Path) -> str | None:
    """Why a commit to *repo* would fail before it is tried, or ``None`` — asked before anything is written.

    One cause is known and it is enough to ask for: the index lock. Git refuses to stage while it exists,
    and a git process that was killed leaves it behind for good, so a repository can sit uncommittable for
    days without anyone having touched it. The answer says who holds it, since when, and how it goes
    (`index_lock`).
    """
    lock = index_lock(repo)
    return lock.told() if lock is not None else None


def has_uncommitted_changes(repo: Path) -> bool:
    """Whether the repository holds content nobody has committed — what a save would commit.

    Takes no pathspec, deliberately. It took one, and the sync status passed it three directories:
    a scratchpad, or any entity of a repository laid out by group, was then committed by a save,
    held back the pull, and was reported as nothing to save — so the GUI withheld the one action
    that would have published it. What counts is `CONTENT_PATHSPEC`'s to say, for every caller.
    """
    rc, out, _ = run_repo_git(repo, *UNCOMMITTED_CONTENT_QUERY)
    return rc == 0 and bool(out)


def staged_content_paths(repo: Path) -> frozenset[str]:
    """The content paths the commit about to be made carries, relative to `repo`: what is staged."""
    return _names(repo, "diff", "--cached", "--name-only", "--no-renames", "--relative", "-z")


def uncommitted_content_paths(repo: Path) -> frozenset[str]:
    """The content paths, relative to `repo`, that the working tree holds and the last commit does not —
    changed, deleted or new. Asked as names, never as a status to be read back."""
    if current_commit(repo) is None:
        return _names(repo, "ls-files", "--cached", "--others", "--exclude-standard", "-z")
    return _names(repo, "diff", "HEAD", "--name-only", "--no-renames", "--relative", "-z") | _names(
        repo, "ls-files", "--others", "--exclude-standard", "-z",
    )


def _names(repo: Path, *question: str) -> frozenset[str]:
    rc, out, _ = run_repo_git(repo, *question, "--", *CONTENT_PATHSPEC)
    return frozenset(name for name in out.split("\0") if name) if rc == 0 else frozenset()


def commits_ahead_of_main(repo: Path) -> int:
    rc, out, _ = run_repo_git(repo, "rev-list", "--count", f"{UPSTREAM_REF}..HEAD")
    try:
        return int(out) if rc == 0 else 0
    except ValueError:
        return 0


@dataclass(frozen=True, slots=True)
class UpstreamStanding:
    """How a checked-out branch stands against the branch it tracks, as that was last fetched."""

    upstream: str
    ahead: int
    behind: int


def standing_against_upstream(repo: Path) -> UpstreamStanding | None:
    """Where the current branch of *repo* stands against its upstream; None where it tracks none.

    Asks nothing of the remote: the upstream is read as the last fetch left it."""
    rc, upstream, _ = run_repo_git(repo, "rev-parse", "--abbrev-ref", "--symbolic-full-name", "@{upstream}")
    if rc != 0 or not upstream:
        return None
    rc, out, _ = run_repo_git(repo, "rev-list", "--left-right", "--count", "@{upstream}...HEAD")
    try:
        behind, ahead = (int(count) for count in out.split())
    except ValueError:
        return None
    return UpstreamStanding(upstream=upstream, ahead=ahead, behind=behind) if rc == 0 else None


def commits_ahead_of_upstream(repo: Path) -> int:
    """Commits on the current branch its upstream does not have; 0 when it has no upstream."""
    standing = standing_against_upstream(repo)
    return standing.ahead if standing is not None else 0


def is_ancestor(repo: Path, ancestor: str, descendant: str) -> bool:
    """Whether `ancestor` is reachable from `descendant` — a push of the second fast-forwards a
    remote at the first.

    The question that separates "this branch carries work we published earlier" from "this branch
    moved for a reason we did not cause". Both look identical as a pair of differing commit ids, and
    only reachability tells them apart.
    """
    rc, _, _ = run_repo_git(repo, "merge-base", "--is-ancestor", ancestor, descendant)
    return rc == 0


def content_is_upstream(repo: Path, ref: str) -> bool:
    """Whether `ref` holds no reviewable content that `origin/main` does not already have.

    Over repository content only, so a branch differing in nothing but runtime state or a commit
    message still counts as merged — which is what "merged externally" means after a squash, where
    no hash survives to compare.

    The one place this is decided. It was spelled twice inside the sync alone, and a third was about
    to be added by the only caller for which a wrong answer is destructive: retiring a review branch
    deletes it from the remote, and a branch is only finished when upstream holds everything on it —
    not when the last *change* it carried closed, because the same branch carries promotions too.
    """
    return content_changed_against_upstream(repo, ref) == ()


def content_changed_against_upstream(repo: Path, ref: str) -> tuple[str, ...] | None:
    """The content paths `ref` changed since it left `origin/main` that `origin/main` does not hold as
    `ref` has them, or None where it cannot be told.

    Two questions, both needed. What the branch changed is asked from where it forked (the merge base):
    a comparison with `origin/main` as it is now also lists everything `main` gained since the fork,
    and reads each of those as removed by the branch. And of what it changed, only what upstream does
    not already say counts, so a branch merged on the host — by a merge commit, a squash, or partly —
    reads as merged even when `main` moved on afterwards.

    None rather than an empty tuple for the failure, because the caller that needs this is deciding
    whether replacing a branch would leave something behind, and "nothing" and "cannot tell" want
    opposite answers there.
    """
    since_fork = _content_paths_differing(repo, f"{UPSTREAM_REF}...{ref}")
    against_upstream = _content_paths_differing(repo, UPSTREAM_REF, ref)
    if since_fork is None or against_upstream is None:
        return None
    return tuple(sorted(since_fork & against_upstream))


def content_changed_since_fork(repo: Path, ref: str) -> tuple[str, ...] | None:
    """The content paths `ref` changed since it left `origin/main`, whatever `origin/main` says of them now;
    None where it cannot be told. What a review reads each side of: whether upstream already holds a path,
    or changed it after the fork, is the review's standing to decide."""
    since_fork = _content_paths_differing(repo, f"{UPSTREAM_REF}...{ref}")
    return None if since_fork is None else tuple(sorted(since_fork))


def commit_of(repo: Path, ref: str) -> str | None:
    """The commit `ref` names in `repo`, or None where it names none."""
    rc, out, _ = run_repo_git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}")
    return out if rc == 0 and out else None


def object_at(repo: Path, revision: str, path: str) -> str | None:
    """The object `revision` holds at `path` (a blob id, for a file), or None where it holds nothing there."""
    rc, out, _ = run_repo_git(repo, "rev-parse", "--verify", "--quiet", f"{revision}:{path}")
    return out if rc == 0 and out else None


def merge_base(repo: Path, one: str, other: str) -> str | None:
    """The commit `one` and `other` last shared: where a branch forked from the line it is compared with."""
    rc, out, _ = run_repo_git(repo, "merge-base", one, other)
    return out if rc == 0 and out else None


def _content_paths_differing(repo: Path, *revisions: str) -> frozenset[str] | None:
    """The content paths that differ between `revisions`, as `git diff` reads them; None on failure.

    Without rename detection, so a moved artifact is both the path it left and the path it reached.
    """
    rc, out, _ = run_repo_git(
        repo, "diff", "--name-only", "--no-renames", "-z", *revisions, "--", *CONTENT_PATHSPEC,
    )
    return frozenset(name for name in out.split("\0") if name) if rc == 0 else None


def remote_ref_commit(enterprise_root: Path, branch: str) -> str | None:
    """The commit `origin/<branch>` points at, or None where the remote has no such branch.

    The commit rather than a yes/no, because a submission that has to survive a crash between the
    push and the local write needs to know *which* commit is published: a ref at the commit the
    submission expected is a completed push to recognise, and a ref at any other commit is someone
    else's work to report rather than overwrite. `remote_ref_exists` is this question with the answer
    thrown away, and is kept as the narrower form for callers that only need presence.
    """
    rc, out, _ = ask_origin(enterprise_root, "ls-remote", "--heads", "origin", branch)
    if rc != 0:
        raise RuntimeError(f"Could not inspect origin for branch '{branch}'")
    first = out.split("\n", 1)[0].strip()
    return first.split()[0] if first else None


def remote_ref_exists(enterprise_root: Path, branch: str) -> bool:
    """Whether `origin/<branch>` exists at all. One reading of the ref, asked two ways."""
    return remote_ref_commit(enterprise_root, branch) is not None


def local_ref_exists(enterprise_root: Path, branch: str) -> bool:
    rc, _, _ = run_repo_git(enterprise_root, "show-ref", "--verify", "--quiet", f"refs/heads/{branch}")
    return rc == 0


def remote_tracking_ref_exists(enterprise_root: Path, branch: str) -> bool:
    """Whether this repository already knows of `origin/<branch>`, without asking the remote.

    The last fetch's answer, not the current one. `remote_ref_exists` asks origin and pays a round
    trip for it; this reads what is on disk, which is what a caller wants when the cost of being
    wrong is low and the cost of the network is a hang.
    """
    rc, _, _ = run_repo_git(
        enterprise_root, "show-ref", "--verify", "--quiet", f"refs/remotes/origin/{branch}"
    )
    return rc == 0


