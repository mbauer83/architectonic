"""The reviews of the enterprise repository, as the deployment holding authority over it reads them.

A review is a working branch on the enterprise remote (`open_review_branches`), addressed by its id: the
branch name without the working-branch prefix. Each is read on three sides (`review_reading`), with the
decisions already recorded for it, and who proposed it is what its commits' trailers say.
"""

from __future__ import annotations

from pathlib import Path

from src.application.modeling.review_read import ReviewOrigin, ReviewRead
from src.application.modeling.review_units import DecisionRecord, verdicts_of
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.enterprise_review.review_reading import review_sides, review_units
from src.infrastructure.git._git_command import run_repo_git
from src.infrastructure.git.commit_trailers import ENGAGEMENT_TRAILER, REQUESTED_BY_TRAILER, trailer_values
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import UPSTREAM_REF, commit_of
from src.infrastructure.git.review_branches import ReviewBranch, open_review_branches


class NoSuchReview(LookupError):
    """No open review has the id asked for."""


def review_id_of(branch: str) -> str:
    """The id a review is addressed by: its branch without the working-branch prefix."""
    return branch.removeprefix(WORKING_BRANCH_PREFIX)


def read_reviews(enterprise_root: Path) -> tuple[ReviewRead, ...]:
    """Every review with anything left to decide, read on three sides."""
    recorded = recorded_decisions(enterprise_root)
    reads = (_read(enterprise_root, branch, recorded) for branch in open_review_branches(enterprise_root))
    return tuple(review for review in reads if review is not None and review.has_open())


def read_review(enterprise_root: Path, review_id: str) -> ReviewRead:
    """The review `review_id` names, or `NoSuchReview`."""
    branch = next(
        (one for one in open_review_branches(enterprise_root) if review_id_of(one.name) == review_id), None,
    )
    read = _read(enterprise_root, branch, recorded_decisions(enterprise_root)) if branch is not None else None
    if read is None:
        raise NoSuchReview(f"No open review is called '{review_id}'.")
    return read


def _read(enterprise_root: Path, branch: ReviewBranch, decisions: tuple[DecisionRecord, ...]) -> ReviewRead | None:
    upstream = commit_of(enterprise_root, UPSTREAM_REF)
    if upstream is None:
        return None
    review_id = review_id_of(branch.name)
    own = tuple(record for record in decisions if record.review_id == review_id)
    with review_sides(enterprise_root, branch, upstream) as sides:
        units = review_units(enterprise_root, branch, sides, verdicts_of(own))
        base = sides.base_commit
    return ReviewRead(
        review_id=review_id, branch=branch.name, tip=branch.tip, main=upstream, base=base,
        origin=_origin(enterprise_root, base, branch.tip), units=units, decisions=own,
    )


def _origin(enterprise_root: Path, base: str, tip: str) -> ReviewOrigin:
    """Who proposed the branch and from which engagement, by its latest commit that says, and when its tip
    was committed."""
    rc, out, _ = run_repo_git(enterprise_root, "log", "--format=%B%x00", f"{base}..{tip}")
    messages = [message for message in out.split("\0") if message.strip()] if rc == 0 else []
    _, when, _ = run_repo_git(enterprise_root, "log", "-1", "--format=%cI", tip)
    return ReviewOrigin(
        engagement=_latest(messages, ENGAGEMENT_TRAILER), submitted_by=_latest(messages, REQUESTED_BY_TRAILER),
        submitted_at=when,
    )


def _latest(messages: list[str], key: str) -> str:
    return next((values[0] for message in messages if (values := trailer_values(message, key))), "")

