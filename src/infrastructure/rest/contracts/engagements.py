"""What the administration of a deployment's engagements answers: the engagements served, a check of a
repository offered as one, and what detaching one would end."""

from __future__ import annotations

from typing import Literal

from src.infrastructure.rest.contracts.access import GrantResponse
from src.infrastructure.rest.contracts.access_reads import AdministratorResponse
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class EngagementFindingResponse(Closed):
    """Something the repository carries. `refuses`: it is not attached for this; otherwise it is reported
    and attached inert."""

    kind: Literal["symlink_outside", "too_large", "access_files", "git_configuration_inert"]
    #: Relative to the repository's root.
    path: str
    detail: str
    refuses: bool


class EngagementFormatResponse(Closed):
    standing: Literal["current", "upgradable", "too_new", "invalid"]
    #: The format contract the repository is stamped with; null where it carries no stamp.
    recorded: str | None
    #: The format contract this product writes.
    product: str
    #: The `arch-repair upgrade` steps it still needs, by id.
    upgrade_steps: list[str]
    #: Why an `invalid` or `too_new` repository is refused.
    reason: str | None


class EngagementCheckResponse(Closed):
    """A repository offered as an engagement, looked at; nothing was attached and nothing kept.

    `outcome`: `current` is attached as it is; `upgradable` is attached read-only until its upgrade is
    accepted; `findings` is attached with the findings left inert; `refused` is not attached. The add is
    held to `digest`: it attaches only what was checked."""

    name: str
    source: str
    outcome: Literal["current", "upgradable", "findings", "refused"]
    format: EngagementFormatResponse
    findings: list[EngagementFindingResponse]
    #: Whether it would be attached read-only.
    read_only: bool
    digest: str


class AwaitingMergeResponse(Closed):
    """Its upgrade is committed and pushed to `branch`, because the remote refused a push to its own
    branch: it is served read-only until that branch is merged upstream and the upgrade accepted again."""

    branch: str
    commit: str
    since: int


class EngagementResponse(Closed):
    """An engagement this deployment serves."""

    name: str
    #: Where its pages and its API are reached: `/e/<name>/`.
    address: str
    #: `start`: the backend's start configuration serves it, and only that configuration stops it.
    #: `attached`: a system administrator attached it, and may detach it.
    origin: Literal["start", "attached"]
    #: What it was attached from, as checked; null for one the start configuration serves.
    source: str | None
    #: Nobody writes to it: the deployment runs read-only, or it was attached needing an upgrade.
    read_only: bool
    #: Attached, and too old to open until its upgrade is accepted: it is not served at its address, and
    #: its upgrade is reviewed and accepted from the administration.
    pending_upgrade: bool
    #: Null unless its upgrade waits on a branch to be merged upstream.
    awaiting_merge: AwaitingMergeResponse | None
    #: The format contract its repository is stamped with; null where it carries no stamp.
    format_contract: str | None
    #: The spaces that hold it, or part of it, by name.
    spaces: list[str]
    administrators: list[AdministratorResponse]
    attached_at: int | None
    attached_by: str | None


class EngagementPageResponse(PageEnvelope):
    items: list[EngagementResponse]


class EngagementDetachPreviewResponse(Closed):
    """What detaching the engagement deactivates. Nothing is deleted: the repository stays where it is,
    and what is listed here is active again when the engagement is attached again under the same name.
    Roles on other engagements, and tokens that also reach another engagement, are not touched."""

    name: str
    #: The roles given on the engagement or on a space of it.
    roles: list[GrantResponse]
    #: The groups that belong to the engagement, by name: they hold nothing on it while it is detached.
    groups: list[str]
    #: How many usable tokens reach this engagement and no other.
    tokens: int
    spaces: list[str]


class UpgradeFileResponse(Closed):
    path: str
    #: A unified diff of the file, or a line saying it is added or removed.
    diff: str


class UpgradeStepResponse(Closed):
    #: The `arch-repair upgrade` step, or `format-contract-stamp` for the stamp itself.
    step_id: str
    description: str
    files: list[UpgradeFileResponse]


class UpgradeReviewResponse(Closed):
    """What upgrading the engagement's repository would change, step by step, worked out on a copy;
    nothing was written. Accepting is held to `digest`. No steps: the repository is current, and
    accepting opens the engagement for writing once its upstream holds what it holds."""

    name: str
    from_format: str | None
    to_format: str
    steps: list[UpgradeStepResponse]
    digest: str


class UpgradeDecisionResponse(Closed):
    decision: Literal["accept", "reject"]
    #: `pushed` to its branch; `branch`: its remote refused that, so it waits on `branch` to be merged;
    #: `local`: the repository has no remote; `nothing`: there was nothing left to apply. Null on a reject.
    published: Literal["pushed", "branch", "local", "nothing"] | None
    branch: str | None
    #: Whether the engagement is still read-only.
    read_only: bool
