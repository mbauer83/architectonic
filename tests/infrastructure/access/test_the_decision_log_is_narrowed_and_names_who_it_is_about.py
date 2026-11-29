"""The decision log read for one account, one outcome, one operation, one engagement, one stretch of time
— and saying who each decision is about. [G17]

A log read only newest-first and whole answers "what did this account do" by paging through everything
everyone did. And an entry named its account and token by id, which a reader then looked up one by one.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.decision_log import DecisionFilter, RecordedDecision
from src.application.access.default_policies import READER, WRITER
from src.application.identity.tokens import mint_token
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.access.sqlite_decision_log import SqliteDecisionLog
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_DECISIONS = "/admin/api/access/decisions"


def _decision(at: int, who: str, operation: str, outcome: str, resource: str) -> RecordedDecision:
    return RecordedDecision(
        at=at, principal_id=who, token_id=None, operation_id=operation, action="write", resource=resource,
        outcome=outcome, reason=None if outcome == "allow" else "not_permitted", determining=(),  # type: ignore[arg-type]
    )


@pytest.fixture
def log(tmp_path: Path) -> SqliteDecisionLog:
    log = SqliteDecisionLog(tmp_path / "decisions.sqlite3")
    for entry in (
        _decision(100, "usr_a", "entities_create_entity", "allow", 'Collection::"ENG-A/-/entity/*"'),
        _decision(200, "usr_a", "entities_delete_entity", "deny", 'Collection::"ENG-A/-/entity/*"'),
        _decision(300, "usr_b", "entities_create_entity", "allow", 'Repository::"ENG-A"'),
        _decision(400, "usr_b", "entities_create_entity", "deny", 'Collection::"ENG-AB/-/entity/*"'),
        _decision(500, "usr_a", "access_create_account", "allow", 'Deployment::"deployment"'),
        _decision(600, "usr_b", "entities_create_entity", "allow", 'Space::"ENG_A/front"'),
    ):
        log.record(entry)
    return log


def _at(log: SqliteDecisionLog, **only: Any) -> list[int]:
    page = log.decisions(only=DecisionFilter(**only))
    assert page.total == len(page.items), "the total counts what was asked for"
    return [entry.at for entry in page.items]


class TestTheLog:
    def test_unnarrowed_is_everything_newest_first(self, log: SqliteDecisionLog) -> None:
        assert _at(log) == [600, 500, 400, 300, 200, 100]

    def test_is_narrowed_by_account_outcome_and_operation(self, log: SqliteDecisionLog) -> None:
        assert _at(log, principal_id="usr_a") == [500, 200, 100]
        assert _at(log, outcome="deny") == [400, 200]
        assert _at(log, operation_id="entities_create_entity") == [600, 400, 300, 100]
        assert _at(log, principal_id="usr_b", outcome="allow") == [600, 300]

    def test_is_narrowed_to_a_stretch_of_time_that_ends_before_its_end(self, log: SqliteDecisionLog) -> None:
        assert _at(log, since=200, until=400) == [300, 200]

    def test_an_engagement_is_itself_and_what_lies_in_it_and_no_engagement_like_it(
        self, log: SqliteDecisionLog,
    ) -> None:
        """`ENG-A` is not `ENG-AB`, and `_` in a name is a character, not a wildcard."""
        assert _at(log, engagement="ENG-A") == [300, 200, 100]
        assert _at(log, engagement="ENG-AB") == [400]
        assert _at(log, engagement="ENG_A") == [600]
        assert _at(log, engagement="ENG") == []

    def test_what_a_reader_states_is_a_value_and_never_part_of_the_question(self, log: SqliteDecisionLog) -> None:
        assert _at(log, principal_id="usr_a' OR '1'='1") == []
        assert _at(log, engagement='%" OR 1=1 --') == []
        assert _at(log, engagement="%") == []

    def test_paging_stays_inside_what_was_asked_for(self, log: SqliteDecisionLog) -> None:
        only = DecisionFilter(operation_id="entities_create_entity")
        first = log.decisions(limit=2, only=only)
        second = log.decisions(limit=2, cursor=first.next_cursor, only=only)

        assert [entry.at for entry in (*first.items, *second.items)] == [600, 400, 300, 100]
        assert first.total == second.total == 4 and second.next_cursor is None


class TestTheRoute:
    def test_narrows_by_what_is_asked_and_names_the_account_and_the_token(self, tmp_path: Path) -> None:
        served: ServedAccounts = serving_accounts(tmp_path)
        account(served.identity, "olga", administrator=True, role=None)
        olga = served.client()
        assert served.log_in(olga, "olga").status_code == 200
        ada = account(served.identity, "ada", role=WRITER)
        ben = account(served.identity, "ben", role=READER)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        minted = mint_token(served.identity, ada.id, name="agent", scope=scope, now=NOW)
        agent = {"Authorization": f"Bearer {minted.text}"}
        served.client().post("/api/entities", json={}, headers=agent)
        bens = served.client()
        assert served.log_in(bens, "ben").status_code == 200
        bens.post("/api/entities", json={}, headers=served.page_headers)

        of_ada = olga.get(_DECISIONS, params={"principal": ada.id}).json()
        refused = olga.get(_DECISIONS, params={"outcome": "deny", "operation": "entities_create_entity"}).json()

        assert of_ada["total"] == len(of_ada["items"]) >= 1
        assert {entry["principal_login"] for entry in of_ada["items"]} == {"ada"}
        assert {entry["token_name"] for entry in of_ada["items"]} == {"agent"}
        assert [(entry["principal_login"], entry["token_name"]) for entry in refused["items"]] == [("ben", None)]
        assert ben.id == refused["items"][0]["principal_id"]

    def test_a_stretch_of_time_is_asked_by_from_and_to(self, tmp_path: Path) -> None:
        served: ServedAccounts = serving_accounts(tmp_path)
        account(served.identity, "olga", administrator=True, role=None)
        olga = served.client()
        assert served.log_in(olga, "olga").status_code == 200
        olga.post("/admin/api/access/groups", json={"name": "team", "scope": "engagement"}, headers=served.page_headers)

        everything = olga.get(_DECISIONS).json()
        before_it_all = olga.get(_DECISIONS, params={"to": 1}).json()
        since_long_ago = olga.get(_DECISIONS, params={"from": 1}).json()

        # Reading the log is administration and is itself recorded, so the log grows between the reads.
        assert everything["total"] >= 1 and before_it_all["total"] == 0
        assert since_long_ago["total"] >= everything["total"]
