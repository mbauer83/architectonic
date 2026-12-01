"""Attaching an engagement to the running deployment, and detaching it.

A repository that needs an upgrade is attached read-only. One too old even to open (its group registry
names a meta-ontology this product no longer reads, say) is attached *pending its upgrade*: it is not
opened, indexed or served; its upgrade is reviewed and accepted from the administration, which opens it.

The add is held to the digest of the check it follows: the repository is fetched (or looked at) again and
attached only if it is still what the administrator was shown. A refused repository is never attached;
an upgradable one is attached read-only. The attachment is deployment data in the access store, so the
engagement is served again at every start until it is detached; it is written to the revocation journal,
so the change history shows who attached and detached what.

Detaching stops serving the engagement and forgets the attachment. Its repository stays where it is.
What is scoped to it alone is deactivated, not deleted: roles on it or on a space of it give nothing,
and tokens that reach it and no other engagement are refused, until it is attached again under the
same name. Roles on other engagements and tokens that also reach another are untouched.
"""

from __future__ import annotations

from collections.abc import Collection
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Protocol

from src.application.engagements.check import (
    EngagementsDirectory,
    RepositoryFetcher,
    RepositoryInspector,
    folder_to_look_at,
)
from src.application.identity.accounts import record
from src.application.identity.context import Identity
from src.application.identity.records import AttachedEngagement
from src.application.repository_confinement import canonical
from src.domain.identity.principal import PrincipalId
from src.domain.repository.engagement_inspection import (
    EngagementSource,
    FolderSource,
    GitSource,
    Inspection,
    SourceRefused,
    acceptable_name,
)

AttachRefusal = Literal["changed_since_checked", "refused", "not_servable", "not_attached"]


class AttachRefused(Exception):
    def __init__(self, code: AttachRefusal, message: str, inspection: Inspection | None = None) -> None:
        self.code: AttachRefusal = code
        self.inspection = inspection
        super().__init__(message)


class EngagementServing(Protocol):
    """This process serving an engagement: from the next request on, or no longer."""

    def serve(self, name: str, root: Path, *, read_only: bool) -> None:
        """Open and serve the repository at `root`; raises `AttachRefused` where it cannot be served."""
        ...

    def withdraw(self, name: str) -> None: ...


@dataclass(frozen=True, slots=True)
class Attaching:
    """What an attach needs of the deployment besides the access store."""

    directory: EngagementsDirectory
    #: The names in use: served, or declared by the workspace configuration.
    taken: Collection[str]
    served_roots: Collection[Path]
    fetcher: RepositoryFetcher
    inspect: RepositoryInspector
    serving: EngagementServing


def _fetched(name: str, source: EngagementSource, attaching: Attaching) -> tuple[Path, bool]:
    """The root to attach, and whether it was cloned for this attach (and is removed if it fails)."""
    match source:
        case FolderSource():
            return folder_to_look_at(attaching.directory, source, attaching.served_roots), False
        case GitSource():
            destination = attaching.directory.destination(name)
            if destination.exists():
                raise SourceRefused(f"The engagements directory has a folder for {name} already.")
            attaching.fetcher.clone(source, destination)
            return destination, True


def _serve_unless_too_old(serving: EngagementServing, name: str, root: Path, *, read_only: bool) -> None:
    """Serve the repository; one that needs an upgrade and is too old to open is left pending its upgrade."""
    try:
        serving.serve(name, root, read_only=read_only)
    except AttachRefused as refused:
        if refused.code != "not_servable" or not read_only:
            raise


def attach_engagement(
    identity: Identity, name: str, source: EngagementSource, *, expected_digest: str, attaching: Attaching,
    by: PrincipalId, now: int,
) -> AttachedEngagement:
    if acceptable_name(name) in attaching.taken:
        raise SourceRefused(f"An engagement called {name} is served already.", about="name")
    root, cloned = _fetched(name, source, attaching)
    try:
        found = attaching.inspect(root, name=name, source=source.stated)
        if found.digest != expected_digest:
            raise AttachRefused(
                "changed_since_checked", "The repository is not what was checked any more. Check it again.", found,
            )
        if found.outcome == "refused":
            raise AttachRefused("refused", "This repository was refused by its check.", found)
        _serve_unless_too_old(attaching.serving, name, root, read_only=found.read_only)
    except BaseException:
        if cloned:
            attaching.fetcher.discard(root)
        raise
    folder = canonical(root).relative_to(canonical(attaching.directory.root)).as_posix()
    attached = AttachedEngagement(name, source.shown, folder, found.read_only, found.digest, now, by)
    try:
        with identity.store.writing() as change:
            change.put_attached_engagement(attached)
            change.unmark_detached(name)
            record(identity, change, now, "engagement-attached", {
                "engagement": name, "by": by, "read_only": str(found.read_only).lower(),
            })
    except BaseException:
        attaching.serving.withdraw(name)
        raise
    return attached


def detach_engagement(
    identity: Identity, name: str, *, serving: EngagementServing, by: PrincipalId, now: int,
) -> AttachedEngagement:
    """Stop serving an engagement attached through the administration; its repository stays."""
    with identity.store.writing() as change:
        attached = next((held for held in change.attached_engagements() if held.name == name), None)
        if attached is None:
            raise AttachRefused(
                "not_attached",
                f"{name} was not attached here: it is served by the backend's start configuration, or not at all.",
            )
        change.drop_attached_engagement(name)
        change.end_awaited_merge(name)
        change.mark_detached(name, now)
        record(identity, change, now, "engagement-detached", {"engagement": name, "by": by})
    serving.withdraw(name)
    return attached
