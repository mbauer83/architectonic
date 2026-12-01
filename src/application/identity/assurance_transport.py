"""How far the assurance store is read over plain HTTP, as the deployment runs now (7.3, C10, SC16).

Where accounts are served over plain HTTP the store serves up to TLP:GREEN (`access.clearance`). A system
administrator may state another level; it is stored in the access store with who stated it and when — which
a settings file cannot say — and holds from the next request, without a restart. Stating none goes back to
TLP:GREEN. That the deployment accepted plain HTTP as a risk does not lift the cap: only this statement does.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.access.clearance import HTTP_DEFAULT_CAP
from src.application.identity.context import Identity, IdentityRefused
from src.application.identity.ports import IdentityView
from src.application.identity.records import AssuranceTransportCapStated
from src.domain.assurance.classification import TLP_NAMES, TLP_ORDER, normalize_tlp
from src.domain.identity.principal import PrincipalId


@dataclass(frozen=True, slots=True)
class AssuranceTransportCap:
    """The cap in force over plain HTTP, the default it replaces, and who stated it where it is not that."""

    level: str
    default: str
    #: Where a system administrator stated the level in force; None where it is the default.
    stated: AssuranceTransportCapStated | None


def http_cap(view: IdentityView) -> str:
    """The most sensitive level the store serves over plain HTTP now."""
    stated = view.assurance_transport_cap()
    return stated.level if stated is not None else HTTP_DEFAULT_CAP


def transport_cap(view: IdentityView) -> AssuranceTransportCap:
    stated = view.assurance_transport_cap()
    return AssuranceTransportCap(http_cap(view), HTTP_DEFAULT_CAP, stated)


def state_transport_cap(identity: Identity, level: str | None, *, by: PrincipalId, now: int) -> None:
    """State the level the store serves over plain HTTP; None goes back to the default. A level that is not
    one of the TLP order's is refused, and nothing is changed."""
    if level is not None and level not in TLP_NAMES:
        raise IdentityRefused("assurance_transport_level", f"The level must be one of {', '.join(TLP_ORDER)}.")
    level = normalize_tlp(level) if level is not None else None
    with identity.store.writing() as change:
        if level is None:
            change.drop_assurance_transport_cap()
        else:
            change.state_assurance_transport_cap(AssuranceTransportCapStated(level, changed_at=now, changed_by=by))
