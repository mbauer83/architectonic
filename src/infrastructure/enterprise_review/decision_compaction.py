"""Compacting the decision records once a day, on the deployment that holds authority over them.

Asked after each background fetch, and acting at most once a day: when the last compaction is a day old or
was never made, the records older than `reviews.decision_retention_days` are dropped from the branch's history
(`decision_records.compact`). When it last ran is this deployment's runtime state, not repository content.
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from pathlib import Path

from src.config.reviews_settings import decision_retention_days
from src.domain.repository.repo_layout import RUNTIME_STATE_DIR
from src.infrastructure.enterprise_review.decision_records import compact

logger = logging.getLogger(__name__)

_LAST_RUN = "review-decisions-compacted"
_EVERY = timedelta(days=1)


def compact_when_due(enterprise_root: Path, *, now: datetime | None = None) -> int | None:
    """Compact the decision records if a day has passed since the last compaction; how many decisions went, or
    None where none was due."""
    moment = now or datetime.now(UTC)
    stamp = enterprise_root / RUNTIME_STATE_DIR / _LAST_RUN
    if _last_run(stamp) > moment - _EVERY:
        return None
    dropped = compact(enterprise_root, retention_days=decision_retention_days(), now=moment)
    stamp.parent.mkdir(parents=True, exist_ok=True)
    stamp.write_text(moment.isoformat(), encoding="utf-8")
    if dropped:
        logger.info("Compacted the review decisions: %d older than the retention period dropped", dropped)
    return dropped


def _last_run(stamp: Path) -> datetime:
    try:
        return datetime.fromisoformat(stamp.read_text(encoding="utf-8").strip())
    except (OSError, ValueError):
        return datetime.min.replace(tzinfo=UTC)
