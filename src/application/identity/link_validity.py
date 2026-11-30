"""How long a link that sets a password stays usable, as the deployment runs now.

The settings give each kind of link its validity (`auth.reset_minutes`, `auth.invite_hours`). A system
administrator may state another, within the same range (`domain.identity.link_validity`), on the
deployment's e-mail page; it is stored in the access store and holds from the next link issued, without
a restart. Stating none goes back to the setting. A link already issued keeps the end it was given.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.identity.context import Identity, IdentityPeriods, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import LinkKind, LinkValidityChanged
from src.domain.identity.link_validity import INVITATION_LINK, RESET_LINK, ValidityRange
from src.domain.identity.principal import PrincipalId

RANGES: dict[LinkKind, ValidityRange] = {"reset": RESET_LINK, "invite": INVITATION_LINK}


@dataclass(frozen=True, slots=True)
class LinkValidity:
    """One kind of link: the validity in force, the setting's, and who stated it in place of the setting."""

    kind: LinkKind
    held_to: ValidityRange
    #: In force, in the range's unit.
    value: int
    #: The settings' value, in the range's unit: what holds where nobody stated another.
    setting: int
    #: Where a system administrator stated the value in force; None where it is the setting.
    stated: LinkValidityChanged | None


def _setting_seconds(periods: IdentityPeriods, kind: LinkKind) -> int:
    return periods.invite_seconds if kind == "invite" else periods.reset_seconds


def validity_seconds(view: IdentityView, periods: IdentityPeriods, kind: LinkKind) -> int:
    """How long a link of `kind` issued now stays usable."""
    stated = view.password_link_validity(kind)
    return stated.seconds if stated is not None else _setting_seconds(periods, kind)


def link_validity(view: IdentityView, periods: IdentityPeriods, kind: LinkKind) -> LinkValidity:
    held_to, stated = RANGES[kind], view.password_link_validity(kind)
    unit_seconds = held_to.seconds(1)
    return LinkValidity(
        kind, held_to, validity_seconds(view, periods, kind) // unit_seconds,
        _setting_seconds(periods, kind) // unit_seconds, stated,
    )


def state_link_validity(
    identity: Identity, values: dict[LinkKind, int | None], *, by: PrincipalId, now: int,
) -> None:
    """State the validity of each kind named, in its range's unit; None goes back to the setting. Refused,
    naming the range, for a value outside it — and then nothing is changed, for either kind."""
    for kind, value in values.items():
        if value is not None and (refusal := RANGES[kind].refusal(value)):
            raise IdentityRefused("reset_link_validity" if kind == "reset" else "invitation_link_validity", refusal)
    with identity.store.writing() as change:
        for kind, value in values.items():
            if value is None:
                change.drop_password_link_validity(kind)
            else:
                change.state_password_link_validity(
                    LinkValidityChanged(kind, RANGES[kind].seconds(value), changed_at=now, changed_by=by),
                )
