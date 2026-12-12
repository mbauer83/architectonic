"""Which repositories an upgrade may write, and how it records what it wrote.

**A repository's format is changed by whoever owns it** (B81). A deployment owns its engagement
repository and pushes it; it does not own its enterprise mirror — that tier is maintained upstream,
and the deployment only pulls it. Upgrading the mirror in place left the migration in its working
tree (``--commit`` means "write", not "git commit"), so the next ``arch-init`` refused the dirty clone
and a container could not start a second time. Committing it instead would put the mirror ahead of its
remote, and sync would then block it as diverged.

Measured before deciding (2026-10-26): a backend serves a mirror at the old format identically — 1,225
REST reads compared, the only difference a date stamp on two re-stamped artifacts — so the mirror does
not need migrating to be read. Hence: the enterprise tier is **evaluated and reported, never written**,
unless the deployment says it owns that tier, with the same ``--admin-mode`` the backend takes for
enterprise writes.

What *is* written is recorded as one recognisable commit where that is unambiguous: the repository is
its own top level (a deployment's clone, not a directory inside a development checkout) and its tree
was clean before the upgrade wrote, so the commit holds nothing but the upgrade's output. Otherwise the
files are left written and the report says why — the operator's own changes are never folded into it.
"""

from __future__ import annotations

import sys
from pathlib import Path

from src.application.repository_upgrade.registry import StepRegistry
from src.application.repository_upgrade.workspace import RepoUpgradeTarget, evaluate_workspace
from src.domain.deployment.repository_tiers import RepositoryTiers
from src.domain.repository.operational_upgrade import CloneOffItsRemote, TierLeftAlone
from src.infrastructure.git.git_repository_state import (
    commit_obstacle,
    has_uncommitted_changes,
    is_repository_top_level,
    standing_against_upstream,
)
from src.infrastructure.git.git_work_commits import (
    FormatUpgradeLeftUncommitted,
    commit_format_upgrade,
    holds_only_an_uncommitted_format_upgrade,
)
from src.infrastructure.git.index_lock import clear_abandoned
from src.infrastructure.repository_upgrade.fs_adapter import (
    FilesystemRepoUpgradeView,
    FilesystemRepoUpgradeWriter,
)
from src.infrastructure.workspace.workspace_init import load_init_state


def resolve_repo_roots(
    *, repo_root: list[str], workspace: str | None, enterprise_root: list[str] | None = None,
    allow_empty: bool = False,
) -> tuple[list[Path], list[Path]]:
    """The named repository roots, and the enterprise tiers — kept apart, because only one is ours."""
    roots = [Path(p).resolve() for p in repo_root]
    enterprise = [Path(p).resolve() for p in enterprise_root or []]
    if workspace is not None:
        state = load_init_state(Path(workspace).resolve())
        if state is None:
            raise SystemExit(f"ERROR: no arch-init state found under {workspace}")
        roots.append(Path(state["engagement_root"]).resolve())
        enterprise.append(Path(state["enterprise_root"]).resolve())
    if not roots and not enterprise and not allow_empty:
        raise SystemExit("ERROR: specify --repo-root (repeatable) and/or --workspace")
    return list(dict.fromkeys(roots)), list(dict.fromkeys(enterprise))


def report_tiers_left_alone(
    tiers: RepositoryTiers, *, registry: StepRegistry, software_version: str
) -> tuple[list[RepoUpgradeTarget], tuple[TierLeftAlone, ...]]:
    """Evaluate each enterprise tier this run does not write, report it, and return its read-only views.

    The views are returned because the canonical-id join still reads every tier: an operational step
    resolving how an artifact is spelled now must see the enterprise copy whether or not it is written.
    The summary goes into the report too, so a rehearsal reading `--json` can say what stays pending.
    """
    upstream = [
        RepoUpgradeTarget(FilesystemRepoUpgradeView(r), FilesystemRepoUpgradeWriter(r)) for r in tiers.owned_upstream
    ]
    report = evaluate_workspace(upstream, registry=registry, software_version=software_version)
    left: list[TierLeftAlone] = []
    for root, repo_report in zip(tiers.owned_upstream, report.per_repo, strict=True):
        pending = sum(1 for result in repo_report.results if result.finding.auto_migratable)
        report_owned_upstream(root, pending)
        left.append(TierLeftAlone(root=str(root), pending=pending))
    return upstream, tuple(left)


def report_owned_upstream(root: Path, pending: int) -> None:
    """Say that an enterprise tier was left alone, and how its owner upgrades it — never skip silently."""
    if pending == 0:
        print(f"  enterprise tier {root}: current", file=sys.stderr)
        return
    print(
        f"  enterprise tier {root}: {pending} upgrade finding(s) left unapplied — this deployment does not "
        "own the enterprise tier, so its format is changed upstream: run `arch-repair upgrade --commit "
        "--repo-root <the enterprise repository>` where it is maintained and push, or pass --admin-mode "
        "where this deployment does own it. A backend reads the older format correctly meanwhile.",
        file=sys.stderr,
    )


def clean_before_writing(roots: tuple[Path, ...]) -> dict[Path, bool]:
    """Which roots had a clean tree before the upgrade wrote — read before, because it decides after."""
    return {
        root: is_repository_top_level(root)
        and (not has_uncommitted_changes(root) or holds_only_an_uncommitted_format_upgrade(root))
        for root in roots
    }


def commit_obstacles(clean_before: dict[Path, bool]) -> list[str]:
    """Why the commit this run promises could not be made, per repository — asked before the first write.

    An index lock whose holder is provably gone is removed first and the removal is said; any other lock is
    left as it is and named with its holder."""
    obstacles: list[str] = []
    for root in (root for root, clean in clean_before.items() if clean):
        if (cleared := clear_abandoned(root)) is not None:
            print(
                f"  {root}: removed the abandoned index lock {cleared.path} — empty since "
                f"{cleared.since:%Y-%m-%d %H:%M:%SZ}, and no process holds it",
                file=sys.stderr,
            )
        if (obstacle := commit_obstacle(root)) is not None:
            obstacles.append(f"{root} cannot be committed to: {obstacle}")
    return obstacles


def report_clones_off_their_remote(tiers: RepositoryTiers) -> tuple[CloneOffItsRemote, ...]:
    """Say which repositories are ahead of or behind the branch they track, and what follows from it.

    Asked after the run has committed, so the upgrade's own commit is counted: a clone the backend only
    pulls is refused by its synchronisation while it is ahead, and nothing else would say so before the
    backend is started."""
    found: list[CloneOffItsRemote] = []
    for root in (*tiers.maintained, *tiers.owned_upstream):
        standing = standing_against_upstream(root) if is_repository_top_level(root) else None
        if standing is None or not (standing.ahead or standing.behind):
            continue
        if standing.ahead:
            print(
                f"  {root}: {standing.ahead} commit(s) ahead of {standing.upstream} — not published. Publish "
                f"them with `git -C {root} push`. For an enterprise clone this deployment only pulls, "
                "synchronisation stays blocked until they are published or dropped.",
                file=sys.stderr,
            )
        if standing.behind:
            print(
                f"  {root}: {standing.behind} commit(s) behind {standing.upstream} as last fetched — the "
                "remote has work this clone does not hold yet.",
                file=sys.stderr,
            )
        found.append(CloneOffItsRemote(str(root), standing.upstream, standing.ahead, standing.behind))
    return tuple(found)


def record_format_upgrade(root: Path, *, clean_before: bool, software_version: str) -> bool:
    """Commit what the upgrade wrote to *root* where that is unambiguous; otherwise say why it is left.

    False only when the commit was due and git refused it: the tree is written and the run has not done
    what it promised. Leaving a tree uncommitted by rule is not a failure.
    """
    if not is_repository_top_level(root):
        print(f"  {root}: upgrade left uncommitted — it is not its own repository", file=sys.stderr)
        return True
    if not clean_before:
        print(
            f"  {root}: upgrade left uncommitted — the tree already had changes, which a format commit "
            "must not carry; review and commit them together",
            file=sys.stderr,
        )
        return True
    if not has_uncommitted_changes(root):
        return True
    try:
        commit = commit_format_upgrade(
            root, f"Upgrade the persisted repository format (arch-repair upgrade, software {software_version})"
        )
    except FormatUpgradeLeftUncommitted as exc:
        print(
            f"  {root}: the upgrade is written and NOT committed — git refused: {exc}. Remove the cause and run "
            "`arch-repair upgrade --commit` again: it commits what this run wrote.",
            file=sys.stderr,
        )
        return False
    print(f"  {root}: format upgrade committed as {commit[:7]}", file=sys.stderr)
    return True
