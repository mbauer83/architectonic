"""The assurance store belongs to one engagement, and is refused under every other's address. [I-21]

A deployment has one assurance store. With several engagements served it is the store of one of them —
the one the backend was started on — and an assurance operation asked at another engagement's address is
refused, over REST and for an MCP tool alike, before anything else about it is decided. Repository
operations at that address are not affected, and a backend serving one engagement behaves as before.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import pytest

from src.application.access.authorization import Denied, Permitted
from src.application.operations import CATALOG
from src.domain.identity.principal import Principal, SessionCredential
from src.domain.operation_resource import AssuranceResource
from src.infrastructure.identity.runtime import AccessRuntime
from tests.support.access_fixtures import ENGAGEMENT, serving_accounts
from tests.support.identity_fixtures import account, cleared

OTHER = "ENG-B"
_ASSURANCE = [operation for operation in CATALOG.by_id.values() if operation.operation_id.startswith("assurance_")]


def _runtime(tmp_path: Path) -> tuple[AccessRuntime, Principal]:
    served = serving_accounts(tmp_path)
    olga = cleared(served.identity, account(served.identity, "olga", administrator=True, role=None))
    return served.access, Principal(olga.id, SessionCredential("ses_1"))


def test_there_are_assurance_operations_to_ask_about() -> None:
    assert len(_ASSURANCE) > 30


@pytest.mark.parametrize("operation", _ASSURANCE[:12], ids=lambda operation: operation.operation_id)
def test_an_assurance_operation_is_refused_under_another_engagements_address(tmp_path: Path, operation) -> None:  # type: ignore[no-untyped-def]
    access, olga = _runtime(tmp_path)

    elsewhere = access.at(OTHER, None).would_permit(olga, operation, AssuranceResource)

    assert isinstance(elsewhere, Denied) and elsewhere.reason == "assurance_elsewhere"
    assert OTHER not in elsewhere.message and ENGAGEMENT not in elsewhere.message, "it names no engagement"


def test_the_same_operation_is_decided_as_ever_under_its_own_engagements_address(tmp_path: Path) -> None:
    access, olga = _runtime(tmp_path)

    here = access.would_permit(olga, CATALOG.by_id["assurance_read_node"], lambda: AssuranceResource(node_id="HAZ@1"))

    assert isinstance(here, Permitted)


def test_an_operation_that_resolves_to_the_store_is_refused_whatever_it_is_called(tmp_path: Path) -> None:
    """The store is recognised by what an operation resolves to as well as by its name."""
    access, olga = _runtime(tmp_path)
    reads_a_repository = CATALOG.by_id["entities_list_entities"]

    as_the_store = access.at(OTHER, None).would_permit(olga, reads_a_repository, AssuranceResource)

    assert isinstance(as_the_store, Denied) and as_the_store.reason == "assurance_elsewhere"


def test_repository_operations_under_the_other_address_are_not_affected(tmp_path: Path) -> None:
    access, olga = _runtime(tmp_path)
    operation = CATALOG.by_id["entities_list_entities"]

    decided = access.at(OTHER, None).would_permit(olga, operation, lambda: operation.resolve({}))

    assert not (isinstance(decided, Denied) and decided.reason == "assurance_elsewhere")


def test_a_backend_that_states_no_engagement_for_the_store_refuses_nothing_on_that_ground(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    olga = cleared(served.identity, account(served.identity, "olga", administrator=True, role=None))
    operation = CATALOG.by_id["assurance_read_node"]

    unstated = replace(served.access, assurance_engagement=None)

    decided = unstated.at(OTHER, None).would_permit(
        Principal(olga.id, SessionCredential("ses_1")), operation, lambda: AssuranceResource(node_id="HAZ@1"),
    )

    assert isinstance(decided, Permitted)


def test_over_http_the_refusal_carries_its_reason_and_the_stores_own_address_does_not_give_it(
    tmp_path: Path,
) -> None:
    from src.infrastructure.rest.routers import _served

    served = serving_accounts(tmp_path)
    for name in (ENGAGEMENT, OTHER):
        _served.serve(_served.ServedEngagement(name, None, tmp_path / name), beside_the_others=True)  # type: ignore[arg-type]
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200

    elsewhere = browser.get(f"/e/{OTHER}/api/assurance/status")
    at_home = browser.get(f"/e/{ENGAGEMENT}/api/assurance/status")

    assert elsewhere.status_code == 403
    assert elsewhere.json()["detail"]["details"]["reason_code"] == "assurance_elsewhere"
    assert not (at_home.status_code == 403 and "assurance_elsewhere" in at_home.text)
