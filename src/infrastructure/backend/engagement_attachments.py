"""The engagements a system administrator attaches, as this process serves them.

The engagements directory is the workspace's `engagements/` folder — the standard layout, where an
engagement's repository is `engagements/<name>/architecture-repository`. A remote repository is cloned
there; a local one must already be inside it.

An attached engagement is served at every start, beside those the start configuration names; one whose
folder has gone is left out with a warning rather than stopping the backend, so that a system
administrator can still sign in and detach it.
"""

from __future__ import annotations

import logging
from argparse import Namespace
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import NoReturn

from src.application.artifacts.query import ArtifactRepository
from src.application.engagements.attach import Attaching, AttachRefused
from src.application.engagements.check import EngagementsDirectory
from src.application.server_locations import without_locations
from src.config.workspace_paths import configured_engagements, load_workspace_config
from src.domain.repository.repo_layout import MODEL
from src.infrastructure.backend._not_servable import RepositoryNotServable
from src.infrastructure.backend._startup_repository import initialise_repo, validate_served_repository
from src.infrastructure.backend.served_engagements import ServingConditions, start_serving, stop_serving
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.routers import _served
from src.infrastructure.workspace.engagement_inspector import inspect_repository
from src.infrastructure.workspace.engagement_sources import FOLDER, HardenedGitFetcher

logger = logging.getLogger(__name__)

#: The workspace's folder of engagements.
ENGAGEMENTS = "engagements"


def engagements_directory(start: Path | None = None) -> EngagementsDirectory | None:
    """The engagements directory of the workspace this process runs in; None outside a workspace."""
    loaded = load_workspace_config(start)
    return EngagementsDirectory(loaded[0] / ENGAGEMENTS) if loaded is not None else None


def declared_names(start: Path | None = None) -> frozenset[str]:
    """The engagement names the workspace configuration gives: none of them is attached under another."""
    loaded = load_workspace_config(start)
    return frozenset(configured_engagements(loaded[1])) if loaded is not None else frozenset()


class ProcessServing:
    """Serves an attached engagement in this process as start-up serves one."""

    def serve(self, name: str, root: Path, *, read_only: bool) -> None:
        served = _served.served()
        conditions = ServingConditions(
            served[0].enterprise_root if served else None, served[0].admin_mode if served else False,
        )
        try:
            repo = initialise_repo(root, conditions.enterprise_root, Namespace(
                admin_mode=conditions.admin_mode, read_only=read_only,
            ))
            validate_served_repository(repo)
        except RepositoryNotServable as refused:
            raise AttachRefused("not_servable", without_locations(str(refused), {root: FOLDER})) from refused
        # The one engagement served so far keeps the assurance items that record none (`engagement_assignment`).
        from src.infrastructure.assurance import served_engagement_upgrade  # noqa: PLC0415

        served_engagement_upgrade.assign_before_another_engagement_is_served()
        start_serving(name, repo, root, conditions, read_only=read_only)

    def withdraw(self, name: str) -> None:
        from src.infrastructure.artifact_index.bootstrap import close_shared_indexes_under  # noqa: PLC0415

        withdrawn = stop_serving(name)
        if withdrawn is not None:
            close_shared_indexes_under(withdrawn.root)


def attaching(directory: EngagementsDirectory, access: AccessRuntime) -> Attaching:
    """What an attach is checked against: the names and folders in use — served, declared by the
    workspace, or attached and waiting for an upgrade."""
    served = _served.served()
    with access.accounts.store.reading() as view:
        waiting = view.attached_engagements()
    return Attaching(
        directory=directory,
        taken=frozenset({
            *declared_names(), *(engagement.name for engagement in served), *(held.name for held in waiting),
        }),
        served_roots=(*(engagement.root for engagement in served), *(directory.root / held.folder for held in waiting)),
        fetcher=HardenedGitFetcher(), inspect=inspect_repository, serving=ProcessServing(),
    )


def attachment_root(access: AccessRuntime, name: str) -> Path | None:
    """Where the repository of an engagement attached here is; None for one that was not."""
    directory = engagements_directory()
    if access.identity is None or directory is None:
        return None
    with access.identity.store.reading() as view:
        attached = next((held for held in view.attached_engagements() if held.name == name), None)
    return directory.root / attached.folder if attached is not None else None


def attached_engagements_to_serve(
    access: AccessRuntime, serving: Mapping[str, Path], refuse: Callable[[str], NoReturn],
) -> list[tuple[str, Path, bool]]:
    """Each engagement attached through the administration — its name, root, and whether it is served
    read-only — to be served at this start beside `serving`."""
    if access.identity is None:
        return []
    with access.identity.store.reading() as view:
        attached = view.attached_engagements()
    directory = engagements_directory()
    if not attached or directory is None:
        return []
    found = []
    for engagement in attached:
        if engagement.name in serving:
            refuse(f"{engagement.name} is attached, and the start configuration names it too: detach it first.")
        root = directory.root / engagement.folder
        if not (root / MODEL).is_dir():
            logger.warning("Attached engagement %s is not served: %s has no repository.", engagement.name, root)
            continue
        found.append((engagement.name, root, engagement.read_only))
    return found


def opened_at_start(
    serving: Mapping[str, Path], attached: list[tuple[str, Path, bool]], enterprise_root: Path | None,
    args: Namespace,
) -> list[tuple[str, ArtifactRepository, Path, bool]]:
    """Open each engagement the start configuration names and each one attached here, as start-up serves
    them: its name, repository, root and whether it is read-only.

    An attached engagement that waits for its upgrade and cannot be opened is left out with a warning —
    it is served for its upgrade's review and acceptance only — so the others are served. Any other
    repository that cannot be opened refuses the start (`RepositoryNotServable`, naming it).
    """
    opened = []
    for name, root, read_only in [*((name, root, False) for name, root in serving.items()), *attached]:
        try:
            repo = initialise_repo(root, enterprise_root, args)
            validate_served_repository(repo)
        except RepositoryNotServable as refused:
            if read_only and name not in serving:
                logger.warning("Attached engagement %s waits for its upgrade and is not opened: %s", name, refused)
                continue
            raise RepositoryNotServable(f"{name}: {refused}") from refused
        opened.append((name, repo, root, read_only))
    return opened
