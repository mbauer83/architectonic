"""Which of a workspace's repositories are git-backed, and in which role.

Read from `arch-workspace.yaml` — the same document `arch-init` resolves — so every process that
needs credentials for the workspace's remotes (the serving backend, a detached start, the updater)
asks one question of one file. It used to live in the backend application module, which made anything
that wanted the answer import the whole FastAPI app to get it.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path

from src.config.workspace_paths import (
    configured_engagements,
    configured_repo_path,
    find_workspace_config,
    parse_workspace_config,
)
from src.infrastructure.git.git_sync import RepoSpec


def configured_git_repos(start: Path | None = None, *, also: Iterable[str] = ()) -> list[RepoSpec]:
    """The git-backed repositories the workspace found from `start` (default: the cwd) declares: its
    active engagement's and the enterprise repository's — and those of the engagements named in `also`,
    which a backend serving several passes, so that none of them is served without being synchronised.
    """
    cfg = find_workspace_config((start or Path.cwd()).resolve())
    if cfg is None:
        return []
    workspace_root = cfg.parent
    config = parse_workspace_config(cfg)
    repos: list[RepoSpec] = []
    for key in ("engagement", "enterprise"):
        spec = config.get(key, {})
        if "git" in spec:
            git_spec = spec["git"]
            rel = git_spec.get("path", f"./{key}-repository")
            repos.append(RepoSpec(path=(workspace_root / rel).resolve(), role=key))  # type: ignore[arg-type]
    declared = configured_engagements(config)
    for name in also:
        spec = declared.get(name)
        if spec is None or "git" not in spec:
            continue  # not declared here, or a local directory: nothing to synchronise it with
        path = configured_repo_path(spec, workspace_root)
        if all(repo.path != path for repo in repos):
            repos.append(RepoSpec(path=path, role="engagement"))
    return repos
