"""Why a decision on a review was refused, in the one vocabulary both surfaces answer it in.

Each refusal names the changes it concerns and what is said of each, because the caller's next step is always
about them: reload the ones that moved, add the needs that are missing, read the verifier's findings.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final, Literal

from src.application.modeling.review_graph import SelectionRefusal
from src.application.modeling.review_units import ChangeKey

ReviewRefusalCode = Literal[
    "review_moved", "not_open", "main_moved", "needs_missing", "needs_rejected", "does_not_verify",
    "reason_required", "remainder_mismatch", "relation_split", "not_droppable",
]

#: The HTTP status each refusal is answered with: a conflict with what the review now is, or a request that
#: cannot be made as it stands.
REVIEW_REFUSAL_STATUS: Final[Mapping[ReviewRefusalCode, int]] = {
    "review_moved": 409, "not_open": 409, "main_moved": 409,
    "needs_missing": 422, "needs_rejected": 422, "does_not_verify": 422, "reason_required": 422,
    "remainder_mismatch": 422, "relation_split": 422, "not_droppable": 422,
}


@dataclass(frozen=True, slots=True)
class ReviewConcern:
    """One change a refusal concerns (None: the refusal is about no one change), and what is said of it."""

    key: ChangeKey | None
    said: str


class ReviewRefused(Exception):
    """A decision on a review that was not made. Nothing was committed, pushed or recorded."""

    def __init__(self, code: ReviewRefusalCode, message: str, concerns: tuple[ReviewConcern, ...] = ()) -> None:
        super().__init__(message)
        self.code: ReviewRefusalCode = code
        self.message = message
        self.concerns = concerns

    @property
    def status(self) -> int:
        return REVIEW_REFUSAL_STATUS[self.code]


_SELECTION_MESSAGES: Final[Mapping[str, str]] = {
    "not_open": "Only open changes can be accepted; some of those chosen are not open.",
    "needs_rejected": "Some of the chosen changes need a change that cannot be accepted.",
    "needs_missing": "The selection leaves out changes it needs; choose them too, or ask for them to be included.",
    "relation_split": (
        "Accepting an entity takes the relations it owns. For each relation named: accept it too (with its "
        "other end), leave both for the rejection, or accept the entity and drop the relation explicitly."
    ),
    "not_droppable": "Only an open relation that an entity being accepted owns can be dropped.",
}


_SELECTION_CODES: Final[Mapping[str, ReviewRefusalCode]] = {
    "not_open": "not_open", "needs_rejected": "needs_rejected", "needs_missing": "needs_missing",
    "relation_split": "relation_split", "not_droppable": "not_droppable",
}


def refused_selection(refusal: SelectionRefusal) -> ReviewRefused:
    """The graph's refusal of a selection, as a decision refusal."""
    code: ReviewRefusalCode = _SELECTION_CODES[refusal.code]
    return ReviewRefused(code, _SELECTION_MESSAGES[code], concerns_of(refusal.concerns))


def concerns_of(said: Mapping[ChangeKey, str]) -> tuple[ReviewConcern, ...]:
    return tuple(ReviewConcern(key, text) for key, text in sorted(said.items()))


def concern_row(concern: ReviewConcern) -> dict[str, str | None]:
    """A concern as both surfaces answer it."""
    return {
        "kind": concern.key.kind if concern.key else None,
        "artifact_id": concern.key.artifact_id if concern.key else None,
        "said": concern.said,
    }
