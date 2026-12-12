"""Read repository sync state from measured Git facts and the current authorization snapshot."""

from collections.abc import Mapping
from dataclasses import asdict, dataclass
from typing import Any

from src.application.enterprise_sync_state import EnterpriseSyncState
from src.application.mutation_authorization import AuthorizationSnapshot, MutationIntent
from src.application.sync_authority import authority_projection
from src.domain.repository.upstream_standing import UpstreamStanding


@dataclass(frozen=True)
class SyncMeasurements:
    engagement_dirty: bool = False
    enterprise_dirty: bool = False
    commits_ahead: int | None = None
    review_url: str | None = None
    #: Each clone against the branch it tracks; None where it tracks none.
    engagement_upstream: UpstreamStanding | None = None
    enterprise_upstream: UpstreamStanding | None = None


_STATUS_LABELS = {
    "synced": "Up to date",
    "accumulating": "Changes in progress",
    "pending": "Awaiting team review",
}


def read_sync_status(
    measurements: SyncMeasurements, *, has_engagement: bool, enterprise: EnterpriseSyncState | None,
    authorization: AuthorizationSnapshot, operation_intents: Mapping[str, MutationIntent],
) -> dict[str, Any]:
    enterprise_info: dict[str, Any] | None = None
    if enterprise is not None:
        enterprise_info = {
            "status": enterprise.status,
            "label": _STATUS_LABELS[enterprise.status],
            "branch": enterprise.branch,
            "branch_tip": enterprise.branch_tip,
            "pushed_at": enterprise.pushed_at,
            "commits_behind": enterprise.commits_behind,
            "has_uncommitted_changes": measurements.enterprise_dirty,
            "upstream": _standing(measurements.enterprise_upstream),
            "health": asdict(enterprise.health) if enterprise.health is not None else None,
        }
        if enterprise.is_accumulating():
            enterprise_info["commits_ahead"] = measurements.commits_ahead
        if enterprise.is_pending() and measurements.review_url:
            enterprise_info["review_url"] = measurements.review_url
    return {
        "engagement": {
            "has_uncommitted_changes": measurements.engagement_dirty,
            "upstream": _standing(measurements.engagement_upstream),
        } if has_engagement else None,
        "enterprise": enterprise_info,
        "authority": authority_projection(authorization, operation_intents),
    }


def _standing(standing: UpstreamStanding | None) -> dict[str, object] | None:
    return dict(standing.to_dict()) if standing is not None else None
