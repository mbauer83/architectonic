"""Root resolution for the backend server CLI.

The FastAPI application itself is built in ``arch_backend_app._build_app`` and the
entry point is ``arch_backend.main`` — this module only answers where the engagement
and enterprise repositories live.
"""

from __future__ import annotations

import os
from pathlib import Path


def resolve_server_roots(
    arg_repo_root: str | None,
    arg_enterprise_root: str | None,
) -> tuple[Path | None, Path | None]:
    """Resolve engagement and enterprise roots.

    Priority: explicit CLI arg > environment variable > arch-init state file.
    Environment variables: ARCH_REPO_ROOT, ARCH_ENTERPRISE_ROOT.
    Returns (engagement_root, enterprise_root), each absolute; either may be None.

    Resolved here, against the directory the server was started in, because everything downstream
    compares these roots with the absolute paths the index records: a relative `--repo-root` served
    reads, and then failed a promotion on "is not in the subpath of" and reported every enterprise
    artifact as not global.
    """
    from src.infrastructure.workspace.workspace_init import load_init_state

    ws = load_init_state()

    eng = (
        Path(arg_repo_root)
        if arg_repo_root
        else Path(os.environ["ARCH_REPO_ROOT"])
        if os.environ.get("ARCH_REPO_ROOT")
        else Path(ws["engagement_root"])
        if ws and "engagement_root" in ws
        else None
    )
    ent = (
        Path(arg_enterprise_root)
        if arg_enterprise_root
        else Path(os.environ["ARCH_ENTERPRISE_ROOT"])
        if os.environ.get("ARCH_ENTERPRISE_ROOT")
        else Path(ws["enterprise_root"])
        if ws and "enterprise_root" in ws
        else None
    )
    return (eng.resolve() if eng is not None else None), (ent.resolve() if ent is not None else None)


def served_engagement_name(engagement_root: Path, *, start: Path | None = None) -> str:
    """The name of the engagement this root is: its name in the workspace configuration, else its directory's.

    What a personal access token's scope names. Read from the root that is served, not from the
    workspace's `active` engagement: a backend started with `--repo-root` serves that repository, whatever
    the workspace would have chosen.
    """
    from src.config.workspace_paths import (  # noqa: PLC0415
        configured_engagements,
        configured_repo_path,
        load_workspace_config,
    )

    loaded = load_workspace_config(start)
    if loaded is not None:
        config_path, config = loaded
        for name, spec in configured_engagements(config).items():
            if configured_repo_path(spec, config_path.parent) == engagement_root.resolve():
                return name
    return engagement_root.resolve().name
