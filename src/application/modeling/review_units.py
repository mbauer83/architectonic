"""The unit a reviewer of the enterprise repository decides: one change of a review branch, read on three sides.

A **change** is one artifact at the granularity the index records it: an entity, a relation, a document, a
diagram, an icon — or, for a path no reader claims, the repository file itself. A relation is its own change, not part
of its source entity's: a promoted entity and a relation from an existing enterprise entity to it live in
different files, and a reviewer must be able to take the entity without the relation.

Each change is read on three sides — where the branch forked from `main` (**base**), the branch tip
(**proposed**), and `main` now (**upstream**) — and what the three say, together with the decisions already
recorded, is its **standing**. Only an `open` change can be accepted.

A change's **digest** is what it is on the proposed side. A decision is keyed to the digest it decided, so a
proposer who changes the same artifact again and pushes it gets a fresh decision.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal, get_args

from src.application.modeling.enterprise_review import ChangeStatus, FieldChange

#: What a change is a change of. `file` is a repository file no reader claims as an artifact.
ChangeKind = Literal["entity", "relation", "document", "diagram", "icon", "file"]

#: Where a change stands. `open` alone can be accepted.
Standing = Literal["open", "upstream", "moved_upstream", "accepted", "rejected"]

#: What a decision did to the changes it names.
Verdict = Literal["accept", "reject"]


def change_kind(text: str) -> ChangeKind | None:
    """The kind `text` names, or None where it names none."""
    return next((kind for kind in get_args(ChangeKind) if kind == text), None)


def change_status(text: str) -> ChangeStatus | None:
    """What `text` says a branch does to an artifact, or None where it says none of the three."""
    return next((status for status in get_args(ChangeStatus) if status == text), None)


@dataclass(frozen=True, slots=True, order=True)
class ChangeKey:
    """Which change: its kind and the id the index records it under (a path, for a repository file).

    Two fields, never one composed string, so no new id syntax appears."""

    kind: ChangeKind
    artifact_id: str


@dataclass(frozen=True, slots=True)
class DecidedChange:
    """One change a recorded decision names, at the digest it was decided at, what the branch did to the
    artifact, and the paths it occupies on the branch: what the proposing deployment compares to know whether
    what it holds is what was decided. A review whose branch is gone is read from these."""

    key: ChangeKey
    digest: str
    name: str
    status: ChangeStatus
    paths: tuple[str, ...] = ()


def standing_of(
    *, base: str | None, proposed: str | None, upstream: str | None, decided: Verdict | None,
) -> Standing:
    """Where a change stands, from its digest on each side and the decision recorded for its proposed digest.

    A decision recorded for this very digest is the answer. Otherwise the content decides: upstream already
    saying what the branch says is `upstream` (accepted here, or merged on the git host); upstream still
    saying what the branch forked from is `open`; anything else means `main` changed it after it was proposed.
    """
    match decided:
        case "accept":
            return "accepted"
        case "reject":
            return "rejected"
        case None:
            pass
    if upstream == proposed:
        return "upstream"
    return "open" if upstream == base else "moved_upstream"


def status_of(*, base: str | None, proposed: str | None) -> ChangeStatus:
    """Whether the branch adds, changes or removes the artifact, from what the two ends of it hold."""
    return "added" if base is None else "removed" if proposed is None else "changed"


@dataclass(frozen=True, slots=True)
class ReviewUnit:
    """One change of a review branch, with what it needs on the proposed side.

    `needs` are the changes that must reach `main` with this one (`review_graph` derives the rest). `paths`
    are the repository paths the change occupies on either side, which an accept writes or removes."""

    key: ChangeKey
    name: str
    status: ChangeStatus
    standing: Standing
    digest: str
    fields: tuple[FieldChange, ...]
    needs: frozenset[ChangeKey]
    paths: tuple[str, ...]
    #: Why the change cannot be accepted as the graph sees it before any rule is applied: a removal whose
    #: referrer on `main` the branch does not change. None where nothing of that kind holds.
    unmet: str | None = None


def decided_digests(
    decisions: Mapping[ChangeKey, Mapping[str, Verdict]], key: ChangeKey, digest: str,
) -> Verdict | None:
    """The verdict a recorded decision gave `key` at `digest`, or None where none was given at that digest."""
    return decisions.get(key, {}).get(digest)


@dataclass(frozen=True, slots=True)
class DecisionRecord:
    """One decision a reviewer made on a review: what it decided, of which changes, by whom and when.

    `reason` is said of a rejection, `commit` of an acceptance (the commit it made on `main`)."""

    decision_id: str
    review_id: str
    tip: str
    engagement: str
    verdict: Verdict
    decided_by: str
    decided_at: str
    changes: tuple[DecidedChange, ...]
    reason: str = ""
    commit: str = ""


def verdicts_of(records: tuple[DecisionRecord, ...]) -> dict[ChangeKey, dict[str, Verdict]]:
    """Per change, the verdict each recorded decision gave it at the digest it decided."""
    verdicts: dict[ChangeKey, dict[str, Verdict]] = {}
    for record in records:
        for change in record.changes:
            verdicts.setdefault(change.key, {})[change.digest] = record.verdict
    return verdicts


def decided_change(unit: ReviewUnit) -> DecidedChange:
    """A change as a decision about it names it."""
    return DecidedChange(unit.key, unit.digest, unit.name, unit.status, unit.paths)
