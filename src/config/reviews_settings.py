"""``reviews.*`` settings accessors: how long a rejection is shown to its engagement, and how long a decision is
kept on the enterprise remote."""

from __future__ import annotations

from src.config import settings


def _reviews_days(key: str, default: int) -> int:
    section = settings.load_settings().get("reviews", {})
    value = section.get(key, default) if isinstance(section, dict) else default
    try:
        return max(1, int(value))
    except (TypeError, ValueError):
        return default


def rejection_notice_days() -> int:
    """Days a proposing deployment shows its engagement a rejection, unless the engagement dismisses it first."""
    return _reviews_days("rejection_notice_days", 90)


def decision_retention_days() -> int:
    """Days the reviewing deployment keeps a decision on `arch/review-decisions` before compacting it away."""
    return _reviews_days("decision_retention_days", 365)
