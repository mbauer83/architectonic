"""Upgrading an engagement that was attached read-only because its repository needed an upgrade.

*Review* runs the `arch-repair upgrade` steps on a copy of the repository and answers what each would
change, file by file, with a digest; nothing in the repository is written. *Accept*, held to that
digest, applies the steps to the repository as one commit by the deployment's machine account —
`Requested-by:` the administrator, `Upgraded-from: format N` — and publishes it: to its branch where the
remote takes the push, otherwise to a branch `arch-upgrade/format-<N>` for its maintainers to merge.
Then the engagement stays read-only until its upstream holds the upgrade and it was pulled; accepting
again then finds nothing left to apply and opens it for writing. *Reject* leaves it attached read-only. Each
decision is written to the revocation journal, so the change history shows it.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Literal, Protocol

from src.application.engagements.attach import AttachRefused, EngagementServing
from src.application.identity.accounts import record
from src.application.identity.context import Identity
from src.application.identity.records import AttachedEngagement
from src.domain.identity.principal import PrincipalId

Published = Literal["pushed", "branch", "local", "nothing"]


@dataclass(frozen=True, slots=True)
class FileChange:
    path: str
    #: A unified diff of the file, or a line saying it was added, moved or removed.
    diff: str


@dataclass(frozen=True, slots=True)
class StepChange:
    step_id: str
    description: str
    files: tuple[FileChange, ...]


@dataclass(frozen=True, slots=True)
class UpgradeReview:
    name: str
    #: The format contract the repository is stamped with now; None where it carries none.
    from_format: str | None
    to_format: str
    steps: tuple[StepChange, ...]

    @property
    def digest(self) -> str:
        stated = [self.name, self.from_format, self.to_format,
                  [[step.step_id, [[change.path, change.diff] for change in step.files]] for step in self.steps]]
        return hashlib.sha256(json.dumps(stated).encode("utf-8")).hexdigest()


class UpgradeRunner(Protocol):
    def review(self, name: str, root: Path) -> UpgradeReview:
        """What the steps would change, worked out on a copy; the repository is not written."""
        ...

    def apply(self, root: Path) -> None: ...


class UpgradePublisher(Protocol):
    def commit(self, root: Path, message: str, trailers: tuple[str, ...]) -> str: ...

    def publish(self, root: Path, *, fallback_branch: str) -> Published:
        """Push the commit to its branch; where that is refused, to `fallback_branch`; `local` where the
        repository has no remote."""
        ...

    def merged(self, root: Path) -> bool:
        """Whether what the repository holds is in its upstream branch: an upgrade published to a branch of
        its own has been merged there and pulled. True for a repository with no remote."""
        ...


@dataclass(frozen=True, slots=True)
class Accepted:
    published: Published
    #: The branch the upgrade waits on for its merge; None unless `published` is `branch`.
    branch: str | None
    read_only: bool


def attached_read_only(identity: Identity, name: str) -> AttachedEngagement:
    with identity.store.reading() as view:
        attached = next((held for held in view.attached_engagements() if held.name == name), None)
    if attached is None or not attached.read_only:
        raise AttachRefused("not_attached", f"{name} was not attached read-only for an upgrade; there is none to make.")
    return attached


def accept_upgrade(
    identity: Identity, name: str, root: Path, *, expected_digest: str, runner: UpgradeRunner,
    publisher: UpgradePublisher, serving: EngagementServing, requested_by: str, by: PrincipalId, now: int,
) -> Accepted:
    attached = attached_read_only(identity, name)
    review = runner.review(name, root)
    if review.digest != expected_digest:
        raise AttachRefused("changed_since_checked", "The upgrade is not what was reviewed any more. Review it again.")
    branch = f"arch-upgrade/format-{review.to_format}"
    published: Published = "nothing" if publisher.merged(root) else "branch"
    commit: str | None = None
    if review.steps:
        runner.apply(root)
        trailers = (f"Requested-by: {requested_by}", f"Upgraded-from: format {review.from_format or 'unstamped'}")
        commit = publisher.commit(root, f"Upgrade the repository to format {review.to_format}", trailers)
        published = publisher.publish(root, fallback_branch=branch)
    opens = published != "branch"
    with identity.store.writing() as change:
        if opens:
            change.drop_attached_engagement(name)
            change.put_attached_engagement(replace(attached, read_only=False))
            change.end_awaited_merge(name)
        elif commit is not None:
            # Read until the branch is merged upstream and the upgrade accepted again: what the banner says.
            change.await_merge(name, branch, commit, now)
        record(identity, change, now, "engagement-upgraded", {
            "engagement": name, "by": by, "published": published, "to_format": review.to_format,
        })
    if opens or review.steps:
        # Opened again as it now is: writable once its upgrade is published, read-only while it waits on
        # a merge — and opened for the first time where it was attached pending its upgrade.
        serving.withdraw(name)
        serving.serve(name, root, read_only=not opens)
    return Accepted(published, branch if published == "branch" else None, read_only=not opens)


def reject_upgrade(identity: Identity, name: str, *, by: PrincipalId, now: int) -> None:
    """Leave the engagement attached read-only, and say so in its history."""
    attached_read_only(identity, name)
    with identity.store.writing() as change:
        record(identity, change, now, "engagement-upgrade-rejected", {"engagement": name, "by": by})
