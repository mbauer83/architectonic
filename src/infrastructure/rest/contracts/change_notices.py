"""Response contracts for the notices an engagement is shown of the rejections of its work."""

from __future__ import annotations

from typing import Literal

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
    review_id: str
    decided_by: str
    decided_at: str
    reason: str
    expires_at: str
    changes: list[RejectedChangeResponse]


class ChangeNoticeListResponse(PageEnvelope):
    """One page of the notices shown, in the order the rejections were decided."""

    items: list[ChangeNoticeResponse]
