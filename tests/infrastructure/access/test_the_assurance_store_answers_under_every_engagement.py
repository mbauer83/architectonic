"""The one assurance store answers under every served engagement's address (7.5, replacing I-21).

The store was one engagement's, and refused under every other's address. Its items now carry the
engagement they were made in and are read where that engagement is read
(`test_assurance_items_are_read_where_their_engagement_is`), so an assurance operation is decided under
any engagement's address as under the first one's: by clearance, with no refusal on the ground of the
address.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.access.authorization import Denied, Permitted
from src.application.operations import CATALOG
from src.domain.identity.principal import Principal, SessionCredential
from src.domain.operation_resource import AssuranceResource
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import account, cleared

OTHER = "ENG-B"
_ASSURANCE_READS = [
    operation for operation in CATALOG.by_id.values()
    if operation.operation_id.startswith("assurance_") and operation.action == "read"
]


def test_there_are_assurance_reads_to_ask_about() -> None:
    assert len(_ASSURANCE_READS) > 10


@pytest.mark.parametrize("operation", _ASSURANCE_READS[:8], ids=lambda operation: operation.operation_id)
def test_an_assurance_read_is_decided_alike_under_either_address(tmp_path: Path, operation) -> None:  # type: ignore[no-untyped-def]
    served = serving_accounts(tmp_path)
    ada = cleared(served.identity, account(served.identity, "ada"))
    principal = Principal(ada.id, SessionCredential("ses_1"))

    here = served.access.would_permit(principal, operation, AssuranceResource)
    elsewhere = served.access.at(OTHER, None).would_permit(principal, operation, AssuranceResource)

    assert isinstance(here, Permitted) and isinstance(elsewhere, Permitted)


def test_a_principal_without_clearance_is_refused_under_either_address(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)
    cy = account(served.identity, "cy")
    principal = Principal(cy.id, SessionCredential("ses_1"))
    operation = CATALOG.by_id["assurance_read_node"]

    for access in (served.access, served.access.at(OTHER, None)):
        decided = access.would_permit(principal, operation, lambda: AssuranceResource(node_id="HAZ@1"))
        assert isinstance(decided, Denied) and decided.reason == "not_permitted"
