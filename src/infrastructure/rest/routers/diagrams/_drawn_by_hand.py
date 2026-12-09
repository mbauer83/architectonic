"""A write refused because it would regenerate a picture drawn by hand, as the published envelope reports it."""

from __future__ import annotations

from src.infrastructure.diagram_body_ownership import BodyWrittenByHand
from src.infrastructure.rest.contracts.errors import ApiError, DrawnByHandDetails
from src.infrastructure.rest.contracts.hand_drawn import HandDrawnResponse


def drawn_by_hand(refused: BodyWrittenByHand) -> ApiError:
    """The sentence a caller stating the field reads, unchanged, under a code of its own; and what the hand
    drew as data, for an editor that words the refusal itself and names no field of the request."""
    return ApiError(
        400, "drawn_by_hand", str(refused),
        DrawnByHandDetails(
            field=refused.field, manual_layout=refused.why.manual_layout,
            hand_drawn=HandDrawnResponse.model_validate(refused.why.to_mapping()),
        ),
    )
