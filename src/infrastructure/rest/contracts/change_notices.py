"""Response contracts for the notices an engagement is shown of the rejections of its work."""

from __future__ import annotations

from typing import Literal

from pydantic import Field

from src.infrastructure.rest.contracts.enterprise_reviews import ChangeKeyResponse
from src.infrastructure.rest.contracts.paging import PageEnvelope
from src.infrastructure.rest.contracts.wire_shape import Closed


class RejectedChangeResponse(ChangeKeyResponse):
    """One artifact a rejection named, and how this engagement had put it forward."""

    name: str
    rejected_as: Literal["change", "promotion"]


class ChangeNoticeResponse(Closed):
    """One rejection of this engagement's work, shown until dismissed or until it expires."""

    notice_id: str
    shown: bool = Field(
        description="False for a dismissed or expired notice listed because its promotions can still be taken back.",
    )
    take_back_left: bool = Field(
        description="Whether any promotion the notice names can still be taken back. False once each was taken "
                    "back, or where the engagement holds the artifact by a later promotion: a take-back is "
                    "then refused (409).",
    )
    review_id: str
    decided_by: str
    decided_at: str
    reason: str
    expires_at: str
    changes: list[RejectedChangeResponse]


class NotRestoredRelation(Closed):
    """A relation taking a promotion back could not restore, and why."""

    connection_id: str
    reason: str


class TakenBackPromotion(Closed):
    """One promotion taken back: where the artifact lies again and what became of its relations."""

    artifact_id: str
    kind: str
    name: str
    reference_id: str
    restored_to: str
    origin: Literal["recorded", "history", "enterprise_path"]
    relations_restored: list[str]
    stand_ins_removed: list[str]
    not_restored: list[NotRestoredRelation]
    removed_from_enterprise_checkout: bool


class SkippedRejection(Closed):
    """A rejected artifact of the notice nothing was done for, and why."""

    artifact_id: str
    reason: str


class TakeBackResponse(Closed):
    """What taking the rejected promotions of a notice back did, or with `dry_run` would do."""

    notice_id: str
    dry_run: bool
    executed: bool
    taken_back: list[TakenBackPromotion]
    skipped: list[SkippedRejection]
    verification_errors: list[str]
    notice_dismissed: bool = Field(
        description="Whether the notice goes with the act, because every artifact it names is a promotion taken "
                    "back; with `dry_run`, whether it would.",
    )


class ChangeNoticeListResponse(PageEnvelope):
    """One page of the notices shown, in the order the rejections were decided."""

    items: list[ChangeNoticeResponse]
