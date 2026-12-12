"""The reviews of the enterprise repository, as the deployment holding authority over it reads them.

A review is a working branch on the enterprise remote (`open_review_branches`), addressed by its id: the
branch name without the working-branch prefix. Each is read on three sides (`review_reading`), with the
decisions already recorded for it, and who proposed it is what its commits' trailers say.

A review whose branch is gone — deleted at the decision that left nothing open on it — is still read by its
id for as long as its decisions are kept: from the records, which name each change and how it was decided.
"""

from __future__ import annotations

from datetime import UTC, datetime
from functools import lru_cache
from pathlib import Path

from src.application.modeling.review_read import ReviewOrigin, ReviewRead, decided_units
from src.application.modeling.review_units import DecidedChange, DecisionRecord, decided_change, verdicts_of
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.enterprise_review.review_reading import review_sides, review_units
from src.infrastructure.git._git_command import run_repo_git
from src.infrastructure.git.commit_trailers import ENGAGEMENT_TRAILER, REQUESTED_BY_TRAILER, trailer_values
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import UPSTREAM_REF, commit_of, merge_base
from src.infrastructure.git.review_branches import ReviewBranch, open_review_branches


class NoSuchReview(LookupError):
    """No review, open or decided, has the id asked for."""


def review_id_of(branch: str) -> str:
    """The id a review is addressed by: its branch without the working-branch prefix."""
    return branch.removeprefix(WORKING_BRANCH_PREFIX)


def read_reviews(enterprise_root: Path) -> tuple[ReviewRead, ...]:
    """Every review with anything left to decide, read on three sides."""
    recorded = recorded_decisions(enterprise_root)
    reads = (_read(enterprise_root, branch, recorded) for branch in open_review_branches(enterprise_root))
    return tuple(review for review in reads if review is not None and review.has_open())


def read_review(enterprise_root: Path, review_id: str) -> ReviewRead:
    """The review `review_id` names — open, or decided and its branch gone — or `NoSuchReview`."""
    branch = next(
        (one for one in open_review_branches(enterprise_root) if review_id_of(one.name) == review_id), None,
    )
    recorded = recorded_decisions(enterprise_root)
    read = (
        _read(enterprise_root, branch, recorded) if branch is not None
        else _read_decided(enterprise_root, review_id, recorded)
    )
    if read is None:
        raise NoSuchReview(f"No review is called '{review_id}'.")
    return read


def _read_decided(enterprise_root: Path, review_id: str, decisions: tuple[DecisionRecord, ...]) -> ReviewRead | None:
    """A review with no open branch, from the decisions recorded for it; None where none were.

    Who proposed it is said only while this checkout still holds the commits of the branch it decided."""
    own = tuple(record for record in decisions if record.review_id == review_id)
    upstream = commit_of(enterprise_root, UPSTREAM_REF)
    if not own or upstream is None:
        return None
    tip = own[-1].tip
    base = merge_base(enterprise_root, upstream, tip) or ""
    said = _origin(enterprise_root, base, tip) if base else ReviewOrigin()
    origin = ReviewOrigin(said.engagement or own[-1].engagement, said.submitted_by, said.submitted_at)
    return ReviewRead(
        review_id=review_id, branch=f"{WORKING_BRANCH_PREFIX}{review_id}", tip=tip, main=upstream, base=base,
        origin=origin, units=decided_units(own), decisions=own,
    )


def working_branch_changes(enterprise_root: Path, branch: str) -> tuple[DecidedChange, ...] | None:
    """Every change this checkout's working branch `branch` makes since it forked, read as its review would
    read it and named as a decision names a change — for a branch no review has seen; None where it cannot be
    told (no such branch, or no `main` to compare with)."""
    tip, upstream = commit_of(enterprise_root, branch), commit_of(enterprise_root, UPSTREAM_REF)
    if tip is None or upstream is None:
        return None
    working = ReviewBranch(branch, tip, ())
    with review_sides(enterprise_root, working, upstream) as sides:
        return tuple(decided_change(unit) for unit in review_units(enterprise_root, working, sides, {}))


def _read(enterprise_root: Path, branch: ReviewBranch, decisions: tuple[DecisionRecord, ...]) -> ReviewRead | None:
    upstream = commit_of(enterprise_root, UPSTREAM_REF)
    if upstream is None:
        return None
    review_id = review_id_of(branch.name)
    return _read_at(enterprise_root, branch, upstream, tuple(r for r in decisions if r.review_id == review_id))


@lru_cache(maxsize=64)
def _read_at(
    enterprise_root: Path, branch: ReviewBranch, upstream: str, own: tuple[DecisionRecord, ...],
) -> ReviewRead:
    """The review of `branch` against `upstream`, with its own decisions.

    Remembered, because everything it reads is named by its arguments — the branch's tip, the commit `main` is
    at, the decisions — and reading three sides of a branch opens three indexes. The list of reviews, a
    review's page and the count in the header ask for the same read again and again while nothing moves."""
    with review_sides(enterprise_root, branch, upstream) as sides:
        units = review_units(enterprise_root, branch, sides, verdicts_of(own))
        base = sides.base_commit
    return ReviewRead(
        review_id=review_id_of(branch.name), branch=branch.name, tip=branch.tip, main=upstream, base=base,
        origin=_origin(enterprise_root, base, branch.tip), units=units, decisions=own,
    )


def _origin(enterprise_root: Path, base: str, tip: str) -> ReviewOrigin:
    """Who proposed the branch and from which engagement, by its latest commit that says, and when its tip
    was committed."""
    rc, out, _ = run_repo_git(enterprise_root, "log", "--format=%B%x00", f"{base}..{tip}")
    messages = [message for message in out.split("\0") if message.strip()] if rc == 0 else []
    rc, when, _ = run_repo_git(enterprise_root, "log", "-1", "--format=%cI", tip)
    submitted_at = ""
    if rc == 0 and when:
        submitted_at = datetime.fromisoformat(when).astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    return ReviewOrigin(
        engagement=_latest(messages, ENGAGEMENT_TRAILER), submitted_by=_latest(messages, REQUESTED_BY_TRAILER),
        submitted_at=submitted_at,
    )


def _latest(messages: list[str], key: str) -> str:
    return next((values[0] for message in messages if (values := trailer_values(message, key))), "")

