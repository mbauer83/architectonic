"""A system administrator may clear themselves, and every other system administrator is told (owner, 2026-12-01).

Old behaviour: a clearance role given to the giver's own account, or to a group the giver is in, was recorded
in the change history and nothing else; the other system administrators were not told that one of them had
widened their own reach into the assurance store. Now each of them is shown a notice at their next login —
the same notices a local recovery or a policy set awaiting re-activation leaves — naming who, which level and
when. The giver, who knows, is not shown it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.default_policies import clearance_role
from src.application.access.grants import Grant
from src.application.identity.accounts import add_member, create_group
from src.application.identity.context import Identity
from src.application.identity.roles import assign_role
from src.domain.assurance.classification import TLP_AMBER
from src.domain.identity.grant_scope import GrantScope
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import NOW, account, identity_in


@pytest.fixture
def identity(tmp_path: Path) -> Identity:
    return identity_in(tmp_path)


def _cleared(identity: Identity, subject_kind: str, subject_id: str, *, by: str) -> None:
    grant = Grant(subject_kind, subject_id, clearance_role(TLP_AMBER), GrantScope())  # type: ignore[arg-type]
    assign_role(identity, grant, actor=by, now=NOW)


def _told(identity: Identity, holder: object) -> list[str]:
    with identity.store.reading() as view:
        return [notice.detail for notice in view.notices_unseen_by(holder.id) if notice.kind == "self-clearance"]  # type: ignore[attr-defined]


def test_clearing_ones_own_account_tells_every_other_administrator_and_not_the_actor(identity: Identity) -> None:
    olga = account(identity, "olga", administrator=True, role=None)
    otto = account(identity, "otto", administrator=True, role=None)

    _cleared(identity, "account", olga.id, by=olga.id)

    [notice] = _told(identity, otto)
    assert "Olga (olga)" in notice and "TLP:AMBER" in notice and "2027-01-15" in notice
    assert _told(identity, olga) == []


def test_clearing_a_group_one_is_in_is_announced_too(identity: Identity) -> None:
    olga = account(identity, "olga", administrator=True, role=None)
    otto = account(identity, "otto", administrator=True, role=None)
    analysts = create_group(identity, name="Analysts", scope="deployment")
    add_member(identity, analysts.id, olga.id, now=NOW)

    _cleared(identity, "group", analysts.id, by=olga.id)

    [notice] = _told(identity, otto)
    assert "through the group Analysts" in notice
    assert _told(identity, olga) == []


def test_clearing_someone_else_is_not_announced(identity: Identity) -> None:
    olga = account(identity, "olga", administrator=True, role=None)
    otto = account(identity, "otto", administrator=True, role=None)
    bo = account(identity, "bo", role=None)

    _cleared(identity, "account", bo.id, by=olga.id)
    others = create_group(identity, name="Others", scope="deployment")
    _cleared(identity, "group", others.id, by=olga.id)

    assert _told(identity, otto) == []


def test_the_other_administrator_is_shown_it_when_logging_in(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    olga = account(served.identity, "olga", administrator=True, role=None)
    account(served.identity, "otto", administrator=True, role=None)
    _cleared(served.identity, "account", olga.id, by=olga.id)

    notices = served.log_in(served.client(), "otto").json()["notices"]

    assert [notice["kind"] for notice in notices] == ["self-clearance"]
    assert "Olga" in notices[0]["detail"]
