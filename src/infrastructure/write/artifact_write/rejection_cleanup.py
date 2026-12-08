"""Binding the rejection sweep to real repositories: the decision records, this deployment's branches, and the
proposals' own files.

A decision is ours when the review it was made on is a branch this deployment published — its local branch is
still here, current or superseded. What a rejected change occupied is compared blob by blob between the tip the
reviewer decided and the branch as this deployment holds it now: unchanged, the change submitted here is the one
rejected; changed since, it is a revision the decision did not see.

A closed proposal records the decision beside its state — the reason, who decided, when — and is broadcast to
every live index, as an integrated one is.
"""

from __future__ import annotations

import logging
from pathlib import Path

from src.application.artifacts.query import ArtifactRepository
from src.application.modeling.proposal_standing import pending_proposals
from src.application.modeling.proposed_change import (
    PROPOSED_CHANGE_TYPE,
    REJECTED_AT,
    REJECTED_BY,
    REJECTED_STATE,
    REJECTION_REASON,
    SUBMITTED_STATE,
)
from src.application.modeling.rejection_sweep import Rejection, rejections
from src.application.modeling.review_units import DecidedChange, DecisionRecord
from src.infrastructure.enterprise_review.decision_records import recorded_decisions
from src.infrastructure.git.enterprise_branch_lifecycle import WORKING_BRANCH_PREFIX
from src.infrastructure.git.git_repository_state import local_ref_exists, object_at
from src.infrastructure.write.artifact_write.proposal_lifecycle import (
    ProposalTransitionRefused,
    mark_proposal_state,
    record_proposal_field,
)

logger = logging.getLogger(__name__)


def close_rejected_changes(repo: ArtifactRepository) -> tuple[tuple[str, Path], ...]:
    """Close every submitted change a reviewer's rejection names; each closed change's id and file."""
    enterprise = repo.enterprise_root
    if enterprise is None:
        return ()
    submitted = [
        proposal for group in pending_proposals(repo.list_entities(artifact_type=PROPOSED_CHANGE_TYPE)).values()
        for proposal in group if proposal.state == SUBMITTED_STATE
    ]
    if not submitted:
        return ()
    found = rejections(
        submitted, recorded_decisions(enterprise),
        is_ours=lambda decision: local_ref_exists(enterprise, _branch_of(decision)),
        still_as_decided=lambda decision, change: _still_as_decided(enterprise, decision, change),
    )
    closed = (_close(repo, rejection) for rejection in found)
    return tuple(one for one in closed if one is not None)


def _branch_of(decision: DecisionRecord) -> str:
    return f"{WORKING_BRANCH_PREFIX}{decision.review_id}"


def _still_as_decided(enterprise: Path, decision: DecisionRecord, change: DecidedChange) -> bool:
    branch = _branch_of(decision)
    return all(
        object_at(enterprise, decision.tip, path) == object_at(enterprise, branch, path)
        for path in change.paths
    )


def _close(repo: ArtifactRepository, rejection: Rejection) -> tuple[str, Path] | None:
    record = repo.get_entity(rejection.proposal_id)
    if record is None:
        return None
    decision = rejection.decision
    try:
        for field, value in (
            (REJECTION_REASON, decision.reason), (REJECTED_BY, decision.decided_by), (REJECTED_AT, decision.decided_at),
        ):
            record_proposal_field(record.path, artifact_id=record.artifact_id, field=field, value=value)
        mark_proposal_state(record.path, artifact_id=record.artifact_id, state=REJECTED_STATE)
    except (ProposalTransitionRefused, OSError):
        logger.exception("Could not close rejected change %s", rejection.proposal_id)
        return None
    return rejection.proposal_id, record.path
