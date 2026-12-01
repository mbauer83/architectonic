"""Several changes of identity made as one.

A set of roles for one subject, a team's worth of memberships, the undoing of a change: each is several
of the changes the single routes make, and has to be all of them or none. This route takes a list of
them and makes them in one transaction of the identity store.

It adds no authority. **Each change is decided as it would be alone**: the route itself asks only that
the caller administers the engagement it is addressed to, and every change in the list is then held to
the operation its own route is — so a list cannot carry a change its sender could not have made by
itself. One that is refused refuses them all, and says which.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Request
from pydantic import Field, model_validator

from src.application.access.decision_log import RecordedDecision
from src.application.access.grants import Grant
from src.application.access.identity_change_preview import made_as_one
from src.application.identity.accounts import disable_account, enable_account
from src.application.identity.context import Identity, IdentityRefused
from src.domain.clock import epoch_seconds
from src.domain.identity.grant_scope import DEPLOYMENT_SCOPE, GrantScope
from src.domain.identity.principal import Principal, PrincipalId, new_principal_id
from src.infrastructure.identity.runtime import AccessRuntime
from src.infrastructure.rest.contracts.access import ChangesMadeResponse
from src.infrastructure.rest.contracts.errors import ApiError, DenialDetails, FieldError, ValidationErrorDetails
from src.infrastructure.rest.contracts.identity_refusals import identity_refusal
from src.infrastructure.rest.contracts.wire_shape import Stated
from src.infrastructure.rest.dependencies import access_dependency, account_caller
from src.infrastructure.rest.routers._access_authority import administers
from src.infrastructure.rest.routers._identity_preview import PREVIEW, previewed
from src.infrastructure.rest.routers._openapi import TAG_ACCESS_ROLES, error_response
from src.infrastructure.rest.routers.access_accounts import NewAccount, creating_an_account
from src.infrastructure.rest.routers.access_groups import adding_a_member, removing_a_member
from src.infrastructure.rest.routers.access_roles import engagement_scope, giving_a_role, taking_a_role

router = APIRouter(tags=[TAG_ACCESS_ROLES])

_Text = Annotated[str, Field(min_length=1, max_length=200)]


class _OfARole(Stated):
    subject_kind: Literal["account", "group"]
    subject_id: _Text
    role: _Text
    #: `engagement`: the engagement this address serves, or one of its spaces. `deployment`: every engagement.
    on: Literal["engagement", "deployment"] = "engagement"
    space: str | None = Field(default=None, max_length=200)


class AssignRole(_OfARole):
    kind: Literal["assign_role"]
    expires_at: int | None = None


class RemoveRole(_OfARole):
    kind: Literal["remove_role"]


class AddMember(Stated):
    kind: Literal["add_member"]
    group_id: _Text
    account_id: _Text
    expires_at: int | None = None


class RemoveMember(Stated):
    kind: Literal["remove_member"]
    group_id: _Text
    account_id: _Text


class SetAccountState(Stated):
    kind: Literal["disable_account", "enable_account"]
    account_id: _Text


class CreateAccount(NewAccount):
    kind: Literal["create_account"]
    #: How later changes of the list name the new account: `new:<ref>` as a `subject_id` or `account_id`.
    ref: str = Field(pattern=r"^[A-Za-z0-9_-]{1,64}$")


Change = Annotated[
    AssignRole | RemoveRole | AddMember | RemoveMember | SetAccountState | CreateAccount,
    Field(discriminator="kind"),
]
#: How a change names an account an earlier change of the same list creates.
_NEW = "new:"


class IdentityChanges(Stated):
    """The changes to make, in the order to make them."""

    changes: list[Change] = Field(min_length=1, max_length=200)

    @model_validator(mode="after")
    def _refs_are_one_each(self) -> IdentityChanges:
        refs = [change.ref for change in self.changes if isinstance(change, CreateAccount)]
        if len(refs) != len(set(refs)):
            raise ValueError("Each account a list creates has a ref of its own.")
        return self


def _with_ids(change: Change, created: Mapping[str, str]) -> Change:
    """`change` with each `new:<ref>` replaced by the id of the account an earlier change created."""
    def resolved(value: str) -> str:
        if not value.startswith(_NEW):
            return value
        if (found := created.get(value.removeprefix(_NEW))) is None:
            message = f"No account {value} is created in this list."
            details = ValidationErrorDetails(field_errors=[FieldError(field="changes", message=message)])
            raise ApiError(422, "validation_error", message, details)
        return found

    fields = [field for field in ("subject_id", "account_id") if hasattr(change, field)]
    named = {field: resolved(getattr(change, field)) for field in fields}
    return change.model_copy(update=named)


#: What one change is: the operation its own route is, the place that operation is decided for, and the
#: making of it.
_One = tuple[str, GrantScope, Callable[[Identity], object]]


def _of_an_account(change: SetAccountState) -> Callable[[Identity], None]:
    def set_state(identity: Identity) -> None:
        act = disable_account if change.kind == "disable_account" else enable_account
        try:
            act(identity, PrincipalId(change.account_id), now=epoch_seconds())
        except IdentityRefused as refused:
            raise identity_refusal(refused) from refused

    return set_state


def _as_alone(access: AccessRuntime, caller: Principal, change: Change, created: Mapping[str, str]) -> _One:
    """`change` as the single route would make it, and what that route is decided as."""
    here = GrantScope(access.engagement or "")
    if isinstance(change, CreateAccount):
        creating = creating_an_account(access, caller.id, change, PrincipalId(created[change.ref]))
        return "access_create_account", DEPLOYMENT_SCOPE, creating
    if isinstance(change, AssignRole | RemoveRole):
        giving = isinstance(change, AssignRole)
        on_the_deployment = change.on == "deployment"
        scope = DEPLOYMENT_SCOPE if on_the_deployment else engagement_scope(access, change.space, giving=giving)
        place = "deployment" if on_the_deployment else "engagement"
        operation = f"access_{'assign' if giving else 'remove'}_{place}_role"
        grant = Grant(
            change.subject_kind, change.subject_id, change.role, scope,
            change.expires_at if isinstance(change, AssignRole) else None,
        )
        make = giving_a_role(access, grant, caller, operation) if giving else taking_a_role(grant, caller.id)
        return operation, DEPLOYMENT_SCOPE if on_the_deployment else here, make
    if isinstance(change, AddMember):
        add = adding_a_member(access, caller, change.group_id, change.account_id, change.expires_at)
        return "access_add_group_member", here, add
    if isinstance(change, RemoveMember):
        remove = removing_a_member(access, caller, change.group_id, change.account_id)
        return "access_remove_group_member", here, remove
    return "access_update_account", DEPLOYMENT_SCOPE, _of_an_account(change)


def _numbered(position: int, refused: ApiError) -> ApiError:
    """The refusal of one change, saying which of the list it was."""
    return ApiError(
        refused.status_code, refused.code, f"Change {position}: {refused.message}", refused.details,
    )


@router.post("/admin/api/access/changes", response_model=ChangesMadeResponse,
             responses={403: error_response("One of the changes is not the caller's to make"),
                        404: error_response("One of the changes names what is not there"),
                        409: error_response("One of the changes is refused"),
                        422: error_response("One of the changes is not one that can be made")},
             summary="Make several changes of identity as one")
def make_identity_changes(
    body: IdentityChanges, request: Request, preview: bool = PREVIEW,
    access: AccessRuntime = Depends(access_dependency),
) -> dict[str, Any]:
    """Create accounts, give and take roles, put accounts into groups and take them out, disable and
    enable accounts — all of the list, in its order, or none of it. A later change names an account an
    earlier one creates as `new:<ref>`.

    Each change is decided as it would be at its own address: a list carries nothing its sender could
    not have done one by one. The first that is refused refuses them all and is named by its place in
    the list. With `preview=true` nothing is made, and the answer says what all of them together would
    take from and give to whom.
    """
    caller = account_caller(request, access)
    # Drawn now, so that a later change of the list can name an account an earlier one creates.
    created = {change.ref: str(new_principal_id()) for change in body.changes if isinstance(change, CreateAccount)}
    changes = []
    for position, change in enumerate(body.changes, start=1):
        try:
            changes.append(_as_alone(access, caller, _with_ids(change, created), created))
        except ApiError as refused:
            raise _numbered(position, refused) from refused

    def make(identity: Identity) -> None:
        for position, (operation, place, one) in enumerate(changes, start=1):
            with identity.store.reading() as view:
                theirs = administers(access, caller, operation)(view, place)
            if not theirs:
                message = f"Change {position}: this is not yours to change."
                raise ApiError(403, "forbidden", message, DenialDetails(reason_code="not_permitted"))
            try:
                one(identity)
            except ApiError as refused:
                raise _numbered(position, refused) from refused

    if preview:
        named = f"changes {body.model_dump_json()}"
        # The ids the preview made its accounts under, so its gained and lost subjects can be named by ref.
        return {"made": 0, "would_change": previewed(access, make, named=named), "batch": None, "created": created}
    batch = made_as_one(access.accounts, make)
    _record_each(access, caller, [operation for operation, _place, _one in changes])
    return {"made": len(changes), "would_change": None, "batch": batch, "created": created}


def _record_each(access: AccessRuntime, caller: Principal, operations: list[str]) -> None:
    """Beside the decision that let the list in: each change that was made, as the operation it is."""
    if access.decision_log is None:
        return
    now = epoch_seconds()
    token = caller.token.token_id if caller.token is not None else None
    for operation in operations:
        access.decision_log.record(RecordedDecision(
            at=now, principal_id=caller.id, token_id=token, operation_id=operation, action="administer",
            resource=f'Repository::"{access.engagement or ""}"', outcome="allow", reason=None,
            determining=("access_make_identity_changes",),
        ))
