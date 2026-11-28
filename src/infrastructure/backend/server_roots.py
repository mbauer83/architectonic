"""Root resolution for the backend server CLI.

The FastAPI application itself is built in ``arch_backend_app._build_app`` and the
entry point is ``arch_backend.main`` — this module only answers where the engagement
and enterprise repositories live.
"""

from __future__ import annotations

import os
from collections.abc import Callable
from pathlib import Path
from typing import NoReturn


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
    """The name of the engagement this root is: its name in the workspace configuration, else the name the
    repository layout gives it.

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
        workspace_root, config = loaded
        for name, spec in configured_engagements(config).items():
            if configured_repo_path(spec, workspace_root) == engagement_root.resolve():
                return name
    # Not declared: an engagement checked out as `engagements/<name>/<repository>` is called by that
    # name, as everything else that reads the layout calls it; any other root by its directory.
    parts = engagement_root.resolve().parts
    if "engagements" in parts[:-1] and parts.index("engagements") + 1 < len(parts) - 1:
        return parts[parts.index("engagements") + 1]
    return engagement_root.resolve().name


def engagements_also_served(
    names: list[str], already: dict[str, Path], refuse: Callable[[str], NoReturn], *, start: Path | None = None,
) -> dict[str, Path]:
    """The roots of the workspace's engagements called `names`, to be served beside those `already` are.

    Only an engagement the workspace configuration declares can be named: the configuration is where a
    name is given to a repository, and a path on the command line would be a second place. A name that
    is not declared, or one that is served already under that name or root, is refused before anything
    is opened.
    """
    from src.config.workspace_paths import (  # noqa: PLC0415
        configured_engagements,
        configured_repo_path,
        load_workspace_config,
    )

    if not names:
        return {}
    loaded = load_workspace_config(start)
    if loaded is None:
        refuse("--engagement names an engagement of the workspace configuration, and none was found.")
    workspace_root, config = loaded
    declared = configured_engagements(config)
    found: dict[str, Path] = {}
    for name in names:
        if name not in declared:
            refuse(f"--engagement {name}: the workspace declares no such engagement ({', '.join(sorted(declared))}).")
        root = configured_repo_path(declared[name], workspace_root)
        if name in already or name in found or root in {*already.values(), *found.values()}:
            refuse(f"--engagement {name}: that engagement is served already.")
        found[name] = root
    return found
