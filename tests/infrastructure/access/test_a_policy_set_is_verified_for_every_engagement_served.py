"""A policy set is the deployment's, so it is verified over every engagement served. [4b.1, 6.3]

A backend serving several engagements has one policy set. What activating it would take from whom is
asked for all of them, whichever engagement's address the question arrives by — or an owner looking at
one engagement would put a set in force that takes access away in another, unseen.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.identity.runtime import AccessRuntime
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts
from tests.support.identity_fixtures import NOW, account

OTHER = "ENG-B"
_NO_DIAGRAM_WRITES = '''
@id("nobody-writes-diagrams")
forbid(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
'''


def _serving_both(tmp_path: Path) -> tuple[AccessRuntime, str]:
    served = serving_accounts(tmp_path)
    bob = account(served.identity, "bob", role=None)
    assign_role(served.identity, Grant("account", bob.id, WRITER, GrantScope(OTHER)), actor="t", now=NOW)
    both = replace(served.access, served=lambda: [(ENGAGEMENT, None), (OTHER, lambda: {"back-office": {}})])
    return both, f"account {bob.id}"


def test_the_grid_is_every_served_engagements_and_names_each_cell_once(tmp_path: Path) -> None:
    access, _bob = _serving_both(tmp_path)

    cells = access.grid_everywhere()

    assert {cell.repository for cell in cells} == {"enterprise", ENGAGEMENT, OTHER}
    assert {cell.space for cell in cells if cell.repository == OTHER} == {None, "back-office"}
    assert len(cells) == len(set(cells))


def test_a_preview_asked_at_one_engagement_shows_what_is_lost_in_another(tmp_path: Path) -> None:
    access, bob = _serving_both(tmp_path)

    changes = access.preview(_NO_DIAGRAM_WRITES).lost
    lost = {(change.subject, change.cell.repository, change.cell.kind) for change in changes}

    assert (bob, OTHER, "diagram") in lost
    assert ("a writer of the engagement", OTHER, "diagram") in lost
    assert ("a writer of the engagement", ENGAGEMENT, "diagram") in lost


def test_the_same_is_asked_whichever_engagement_the_runtime_is_for(tmp_path: Path) -> None:
    access, _bob = _serving_both(tmp_path)

    here, there = access.preview(_NO_DIAGRAM_WRITES), access.at(OTHER, None).preview(_NO_DIAGRAM_WRITES)

    assert set(here.lost) == set(there.lost) and here.digest == there.digest


def test_a_backend_serving_one_engagement_asks_about_that_one(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)

    assert served.access.grid_everywhere() == served.access.grid()
    assert served.access.subjects_everywhere() == served.access.subjects()
