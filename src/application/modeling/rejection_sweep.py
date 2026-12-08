"""Which submitted changes a reviewer's rejection closes, decided from the decision records alone.

The proposing deployment's half of a rejection. A decision names the review it was made on (the branch), each
change it rejected at the digest it rejected, and the paths that change occupies. A submitted change here is
rejected when a rejection on one of this deployment's branches names its target and what this deployment holds of
that target is still what was rejected — so a change revised and submitted again after the decision is not
closed by a decision about its earlier form.

Pure: whether a branch is this deployment's, and whether its content is still what was decided, are asked
through the two functions the caller supplies.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable
from dataclasses import dataclass

from src.application.modeling.proposal_standing import PendingProposal
from src.application.modeling.review_units import DecidedChange, DecisionRecord
from src.domain.artifact_id import canonical_reference_key


@dataclass(frozen=True, slots=True)
class Rejection:
    """A submitted change, and the decision that rejected it."""

    proposal_id: str
    decision: DecisionRecord


def rejections(
    submitted: Iterable[PendingProposal], decisions: Iterable[DecisionRecord], *,
    is_ours: Callable[[DecisionRecord], bool],
    still_as_decided: Callable[[DecisionRecord, DecidedChange], bool],
) -> tuple[Rejection, ...]:
    """Each submitted change a rejection on one of our branches closes, with the latest such rejection."""
    rejected_targets: dict[str, tuple[DecisionRecord, DecidedChange]] = {
        canonical_reference_key(change.key.artifact_id): (decision, change)
        for decision in decisions if decision.verdict == "reject" and is_ours(decision)
        for change in decision.changes
    }
    found: list[Rejection] = []
    for proposal in submitted:
        hit = rejected_targets.get(canonical_reference_key(proposal.target_id))
        if hit is not None and still_as_decided(*hit):
            found.append(Rejection(proposal.proposal_id, hit[0]))
    return tuple(found)
