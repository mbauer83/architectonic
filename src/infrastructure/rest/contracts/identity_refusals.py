"""An identity use case's refusal as the typed error a client receives."""

from __future__ import annotations

from src.application.identity.context import IdentityRefused, RefusalCode, SpaceMemberPlaced
from src.infrastructure.rest.contracts.errors import (
    ApiError,
    DenialDetails,
    FieldError,
    HeldElsewhereResponse,
    SpaceMemberPlacedDetails,
    ValidationErrorDetails,
)

#: The request field each refusal is about, where it is about one.
_FIELDS: dict[RefusalCode, str] = {
    "login_taken": "login",
    "email_taken": "email",
    "password_unacceptable": "password",
    "password_common": "password",
    "password_breached": "password",
    "password_contains_context_word": "password",
    "token_lifetime": "lifetime_days",
    "token_name": "name",
    "unknown_role": "role",
    "group_scope": "subject_id",
    "group_name": "name",
    "display_name_unacceptable": "display_name",
    "email_unacceptable": "email",
    "space_name": "name",
    "space_member": "members",
    "reset_link_validity": "reset_minutes",
    "invitation_link_validity": "invitation_hours",
    "assurance_transport_level": "level",
    "deployment_only_role": "role",
}
#: Refusals of authority: the caller is who they say, and may not do this.
_NOT_THEIRS: frozenset[RefusalCode] = frozenset({"group_authority"})
_ABSENT: frozenset[RefusalCode] = frozenset({
    "unknown_account", "unknown_group", "unknown_token", "unknown_grant", "unknown_space", "link_unusable",
})


def identity_refusal(refused: IdentityRefused) -> ApiError:
    message = str(refused)
    if isinstance(refused, SpaceMemberPlaced):
        held = [HeldElsewhereResponse(engagement=one.engagement, kind=one.kind, group=one.group, space=one.space)
                for one in refused.held]
        return ApiError(409, "space_member_placed", message, SpaceMemberPlacedDetails(held=held))
    if refused.code in _ABSENT:
        return ApiError(404, "not_found", message)
    if refused.code in _NOT_THEIRS:
        return ApiError(403, "forbidden", message, DenialDetails(reason_code=refused.code))
    if (field := _FIELDS.get(refused.code)) is not None:
        details = ValidationErrorDetails(field_errors=[FieldError(field=field, message=message)])
        return ApiError(422, "validation_error", message, details)
    return ApiError(409, "conflict", message)
