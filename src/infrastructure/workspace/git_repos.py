"""Which of a workspace's repositories are git-backed, and in which role.

Read from `arch-workspace.yaml` — the same document `arch-init` resolves — and every location in it read
by `configured_repo_path`, the one reader of where a workspace says a repository is cloned.

Two questions, answered from two starting points. `configured_git_repos` asks of the workspace found from
a directory, for a process that has nothing else to go by (a detached start, the updater). A serving
backend asks `served_git_repos` of the roots it serves: the directory it was started in may hold a
different workspace altogether — the product's own checkout, say — and the repositories it polls and the
credentials it verifies are those of what it serves.
"""

from __future__ import annotations

from collections.abc import Sequence
from pathlib import Path

from src.config.workspace_paths import configured_engagements, configured_repo_path, load_workspace_config
from src.infrastructure.git.git_sync import RepoSpec


def configured_git_repos(start: Path | None = None) -> list[RepoSpec]:
    """The git-backed repositories the workspace found from `start` (default: the cwd) declares: its
    active engagement's and the enterprise repository's, where the workspace says each is cloned."""
    loaded = load_workspace_config((start or Path.cwd()).resolve())
    if loaded is None:
        return []
    workspace_root, config = loaded
    return [
        RepoSpec(path=configured_repo_path(config[role], workspace_root), role=role)  # type: ignore[arg-type]
        for role in ("engagement", "enterprise")
        if "git" in config.get(role, {})
    ]


def served_git_repos(engagement_roots: Sequence[Path], enterprise_root: Path | None) -> list[RepoSpec]:
    """The repositories a backend serves that are clones of a remote, each at the root it is served from.

    Where a repository is, is the served root's to say — the root the backend was started with, by flag,
    environment or init state (`server_roots.resolve_server_roots`) — and nothing here works it out again.
    Whether it is a clone is what the workspace that declares it says, and that workspace is the one the
    served engagement lies in, never the one the process happened to start in: a backend started from a
    product checkout to serve a deployment elsewhere read the checkout's declaration, and polled the
    checkout's enterprise clone every minute instead of the repository it served.
    """
    roots = [root.resolve() for root in engagement_roots]
    if not roots:
        return []
    loaded = load_workspace_config(roots[0])
    if loaded is None:
        return []
    workspace_root, config = loaded
    declared = [config["engagement"], config["enterprise"], *configured_engagements(config).values()]
    clones = {configured_repo_path(spec, workspace_root) for spec in declared if "git" in spec}
    served: list[tuple[Path, str]] = [
        *((root, "engagement") for root in roots),
        *([(enterprise_root.resolve(), "enterprise")] if enterprise_root else []),
    ]
    repos: list[RepoSpec] = []
    for path, role in served:
        if path in clones and all(repo.path != path for repo in repos):
            repos.append(RepoSpec(path=path, role=role))  # type: ignore[arg-type]
    return repos
