"""What a backend opens before it serves: its access runtime and every engagement, served.

Apart from the entry point so that `arch_backend` stays about the process. Everything here is the server's
own work and acts as the system (`system_work.as_the_system`), bound once, at `open_what_is_served`.
"""

from __future__ import annotations

import argparse
import logging
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from src.application.access.system_work import as_the_system
from src.infrastructure.backend._access_startup import open_configured_access
from src.infrastructure.backend._not_servable import RepositoryNotServable
from src.infrastructure.backend.engagement_attachments import attached_engagements_to_serve, opened_at_start
from src.infrastructure.backend.server_roots import engagements_also_served, served_engagement_name

if TYPE_CHECKING:
    from src.application.artifacts.query import ArtifactRepository
    from src.infrastructure.identity.runtime import AccessRuntime

logger = logging.getLogger(__name__)


@as_the_system()
def open_what_is_served(
    args: argparse.Namespace, parser: argparse.ArgumentParser, repo_root_path: Path, enterprise_root_path: Path | None,
) -> "AccessRuntime":
    """Open the access runtime and every engagement served, and serve them: the server's own work, so it
    acts as the system — a policy set taken up, an account purged after its retention, a transaction
    recovered, a group registry repaired are recorded as the system's, not the local user's or nobody's.

    Bound here and only here: the server that runs afterwards answers each request as whoever made it."""
    # Before anything is indexed: a backend that must not serve accounts as configured should say so at once.
    access = open_configured_access(parser.error, repo_root_path)
    serving = {served_engagement_name(repo_root_path, start=Path.cwd()): repo_root_path}
    serving |= engagements_also_served(args.also_serve, serving, parser.error)
    attached = attached_engagements_to_serve(access, serving, parser.error)
    try:
        opened = opened_at_start(serving, attached, enterprise_root_path, args)
    except RepositoryNotServable as refused:
        logger.error("Startup aborted — %s\nFix it and restart.", refused)
        sys.exit(1)
    _configure_server_state(opened, enterprise_root_path, args, access)
    return access


def _configure_server_state(
    opened: "list[tuple[str, ArtifactRepository, Path, bool]]", enterprise_root_path: Path | None,
    args: argparse.Namespace, access: "AccessRuntime",
) -> None:
    """Serve every opened engagement — each read-only where `args` says so for all, or its attachment
    does for it — and install the one write executor that authorizes each change against the engagement
    it is addressed to."""
    from src.infrastructure.backend.served_engagements import (
        ServingConditions,
        of_the_addressed_engagement,
        start_serving,
        stop_serving_everything,
    )
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import install_mutation_executor
    from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
    from src.infrastructure.write.workspace_authorization import ServedAuthorizationSnapshots

    conditions = ServingConditions(enterprise_root_path, args.admin_mode)
    stop_serving_everything()
    for name, repo, root, read_only in opened:
        # The lifespan starts a watcher for each engagement served at start.
        start_serving(name, repo, root, conditions, read_only=args.read_only or read_only, watched=False)
        if args.read_only:
            from src.infrastructure.workspace.write_block_manager import block_repo
            block_repo(root, reason="read_only")

    install_mutation_executor(
        build_workspace_mutation_executor(
            ServedAuthorizationSnapshots(of_the_addressed_engagement), attribution=access.attribution_of,
        )
    )
