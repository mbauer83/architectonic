"""The decision log (acceptance 3.6; SC25). Old behaviour: nothing recorded who did or was refused what."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.application.access.decision_log import day_of
from src.application.access.default_policies import ADMIN, READER, WRITER
from src.application.identity.tokens import mint_token
from src.domain.clock import epoch_seconds, frozen_now
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.access.sqlite_decision_log import SqliteDecisionLog
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account

_DAY = 86400
#: A forbid whose condition overflows when evaluated: in force only where it was activated before something
#: under it changed, since activation refuses it (SC08).
_ERRORS = '''
@id("forbid-that-errors")
forbid(principal, action, resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram"
       && 9223372036854775807 + (if resource.type == "" then 1 else 2) > 0 };
'''
_FORBID = '''
@id("nobody-writes-diagrams")
forbid(principal, action in Action::"write", resource)
when { resource is Collection && resource.kind == ArtifactKind::"diagram" };
'''


def _session(served: ServedAccounts, login: str, *, role: str | None, administrator: bool = False) -> tuple[Any, str]:
    made = account(served.identity, login, role=role, administrator=administrator)
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser, made.id


def _recorded(served: ServedAccounts, operation_id: str) -> list[Any]:
    return [found for found in _log(served).decisions().items if found.operation_id == operation_id]


def _log(served: ServedAccounts) -> SqliteDecisionLog:
    assert isinstance(served.access.decision_log, SqliteDecisionLog)
    return served.access.decision_log


class TestWhatIsRecorded:
    def test_a_write_is_recorded_in_full(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, ada_id = _session(served, "ada", role=WRITER)

        browser.post("/api/entities", json={}, headers=served.page_headers)

        (entry,) = _recorded(served, "entities_create_entity")
        assert (entry.principal_id, entry.action, entry.outcome, entry.reason) == (ada_id, "write", "allow", None)
        assert entry.resource == f'Collection::"{ENGAGEMENT}/-/entity/*"'
        assert entry.determining == (f"grant:account:{ada_id}:writer:engagement:{ENGAGEMENT}",)
        assert entry.token_id is None

    def test_a_denial_records_the_reason_and_the_policy_that_determined_it(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path, deployment_policies=_FORBID)
        browser, ada_id = _session(served, "ada", role=WRITER)

        browser.put("/api/diagrams/ARC@1.x", json={}, headers=served.page_headers)

        (entry,) = [found for found in _log(served).decisions().items if found.outcome == "deny"]
        assert (entry.principal_id, entry.operation_id) == (ada_id, "diagrams_replace_diagram")
        assert entry.reason == "not_permitted"
        assert entry.determining == ("nobody-writes-diagrams",)

    def test_a_denial_by_an_evaluation_error_records_the_policy_that_erred(self, tmp_path: Path) -> None:
        """SC08: an evaluation error denies, and the decision log names the erroring policy."""
        served = serving_accounts(tmp_path, deployment_policies=_ERRORS)
        browser, ada_id = _session(served, "ada", role=WRITER)

        refused = browser.put("/api/diagrams/ARC@1.x", json={}, headers=served.page_headers)

        assert refused.status_code == 403
        (entry,) = [found for found in _log(served).decisions().items if found.outcome == "deny"]
        assert (entry.principal_id, entry.reason) == (ada_id, "policy_error")
        assert any("forbid-that-errors" in determined for determined in entry.determining)

    def test_a_refused_read_is_recorded_in_full_too(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        browser, ada_id = _session(served, "ada", role=None)

        browser.get("/api/entities")

        (entry,) = [found for found in _log(served).decisions().items if found.outcome == "deny"]
        assert (entry.principal_id, entry.action, entry.reason) == (ada_id, "read", "not_permitted")

    def test_a_token_write_names_the_token(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        token = mint_token(served.identity, ada.id, name="agent", scope=scope, now=epoch_seconds())

        served.client().post("/api/entities", json={}, headers={"Authorization": f"Bearer {token.text}"})

        (entry,) = _recorded(served, "entities_create_entity")
        assert entry.token_id == token.record.id

    def test_allowed_reads_are_counted_per_principal_resource_and_day_and_not_listed(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        with frozen_now(NOW):
            browser, ada_id = _session(served, "ada", role=READER)
            for _ in range(5):
                browser.get("/api/entities")
        with frozen_now(NOW + _DAY):
            tomorrow = served.client()
            served.log_in(tomorrow, "ada")
            tomorrow.get("/api/entities")

        counts = {
            (count.day, count.count) for count in _log(served).read_counts(since_day=0).items
            if count.principal_id == ada_id and count.resource == f'Collection::"{ENGAGEMENT}/-/entity/*"'
        }
        listed = _recorded(served, "entities_list_entities")

        assert counts == {(day_of(NOW), 5), (day_of(NOW + _DAY), 1)}
        assert listed == []

    def test_building_a_tool_listing_records_nothing(self, tmp_path: Path) -> None:
        from src.application.operations import CATALOG
        from src.domain.identity.principal import Principal, SessionCredential
        from src.domain.operation_resource import Deployment

        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=READER)

        for operation in CATALOG.by_id.values():
            served.access.would_permit(Principal(ada.id, SessionCredential("ses")), operation, Deployment)

        assert _log(served).decisions().items == ()
        assert _log(served).read_counts(since_day=0).items == ()

    def test_listing_the_tools_of_a_mount_records_nothing_and_calling_one_does(self, tmp_path: Path) -> None:
        import asyncio

        from src.infrastructure.mcp.operation_server import enforce_tool_access
        from tests.infrastructure.test_every_operation_is_decided_for_its_principal import (
            _context,
            _listing,
            _principal_of,
        )

        served = serving_accounts(tmp_path)
        ada = account(served.identity, "ada", role=WRITER)
        scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
        # Minted at the fixture's clock, which is what `_principal_of` resolves it at.
        token = mint_token(served.identity, ada.id, name="agent", scope=scope, now=NOW)
        principal = _principal_of(served, {"Authorization": f"Bearer {token.text}"})

        assert _listing(served, "write", principal)
        assert _log(served).decisions().items == ()
        assert _log(served).read_counts(since_day=0).items == ()

        async def the_tool(_ctx: Any) -> None:
            return None

        call = {"name": "artifact_create_entity", "arguments": {"artifact_type": "requirement", "name": "x"}}
        asyncio.run(enforce_tool_access(_context(served, "tools/call", principal, call), the_tool))

        (entry,) = _log(served).decisions().items
        assert (entry.operation_id, entry.outcome) == ("entities_create_entity", "allow")
        assert entry.token_id == token.record.id

    def test_a_single_user_backend_keeps_no_log(self) -> None:
        from src.infrastructure.identity.runtime import single_user_access

        assert single_user_access().decision_log is None


class TestWhoReadsIt:
    def test_a_system_administrator_reads_decisions_and_counts(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        reader, reader_id = _session(served, "ada", role=READER)
        reader.get("/api/entities")
        reader.post("/api/entities", json={}, headers=served.page_headers)

        answer = owner.get("/admin/api/access/decisions")
        counts = owner.get("/admin/api/access/read-counts")

        assert (answer.status_code, counts.status_code) == (200, 200)
        refused = [entry for entry in answer.json()["items"] if entry["principal_id"] == reader_id]
        assert [(entry["operation_id"], entry["outcome"]) for entry in refused] == [("entities_create_entity", "deny")]
        assert any(
            count["principal_id"] == reader_id and count["count"] == 1 for count in counts.json()["items"]
        )

    def test_the_log_is_read_a_page_at_a_time_newest_first_and_no_decision_twice(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        reader, reader_id = _session(served, "ada", role=READER)
        for _ in range(5):
            reader.post("/api/entities", json={}, headers=served.page_headers)

        seen: list[dict[str, Any]] = []
        cursor: str | None = None
        for _ in range(10):
            asked = {"limit": 2} if cursor is None else {"limit": 2, "cursor": cursor}
            body = owner.get("/admin/api/access/decisions", params=asked).json()
            assert len(body["items"]) <= 2
            seen += body["items"]
            cursor = body["next_cursor"]
            if cursor is None:
                break

        assert cursor is None
        # Five refusals in one second: the order within it is the order of recording, so none repeats or is lost.
        assert len([entry for entry in seen if entry["principal_id"] == reader_id]) == 5
        assert [entry["at"] for entry in seen] == sorted((entry["at"] for entry in seen), reverse=True)
        assert body["total"] >= 5

    def test_read_counts_are_read_a_page_at_a_time_and_no_count_twice(self, tmp_path: Path) -> None:
        log = _log(serving_accounts(tmp_path))
        day = day_of(epoch_seconds())
        cells = [(day - back * _DAY, who, what) for back in (0, 1) for who in ("p1", "p2") for what in ("a", "b")]
        for at, who, what in cells:
            log.count_read(day=at, principal_id=who, resource=what)

        seen: list[tuple[int, str, str]] = []
        cursor: str | None = None
        for _ in range(10):
            page = log.read_counts(since_day=0, limit=3, cursor=cursor)
            seen += [(count.day, count.principal_id, count.resource) for count in page.items]
            cursor = page.next_cursor
            if cursor is None:
                break

        assert seen == sorted(cells, key=lambda cell: (-cell[0], cell[1], cell[2]))
        assert page.total == len(cells)
        assert log.read_counts(since_day=day).total == 4

    def test_read_counts_are_narrowed_to_one_account_and_counted_as_asked(self, tmp_path: Path) -> None:
        """[G17] `principal` on the read counts, applied in the store, with `total` counting what was asked."""
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        log, day = _log(served), day_of(epoch_seconds())
        for who, what in (("p1", "a"), ("p1", "b"), ("p2", "a")):
            log.count_read(day=day, principal_id=who, resource=what)

        answer = owner.get("/admin/api/access/read-counts", params={"principal": "p1", "limit": 1})

        assert answer.status_code == 200, answer.text
        body = answer.json()
        assert [count["principal_id"] for count in body["items"]] == ["p1"]
        assert body["total"] == 2 and body["next_cursor"] is not None
        following = owner.get(
            "/admin/api/access/read-counts", params={"principal": "p1", "cursor": body["next_cursor"]},
        ).json()
        assert [(count["principal_id"], count["resource"]) for count in following["items"]] == [("p1", "b")]

    def test_a_cursor_the_log_did_not_issue_starts_from_the_newest(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, _ = _session(served, "owner", role=None, administrator=True)
        reader, _ = _session(served, "ada", role=READER)
        reader.post("/api/entities", json={}, headers=served.page_headers)

        answer = owner.get("/admin/api/access/decisions", params={"cursor": "not-one"})

        assert answer.status_code == 200
        assert answer.json()["items"]

    @pytest.mark.parametrize("path", ["/admin/api/access/decisions", "/admin/api/access/read-counts"])
    @pytest.mark.verifies("REQ@1796315253.7iFWyP9")
    def test_nobody_else_does_not_even_an_admin_of_the_engagement(self, tmp_path: Path, path: str) -> None:
        served = serving_accounts(tmp_path)
        admin, _ = _session(served, "admin", role=ADMIN)

        refused = admin.get(path)

        assert refused.status_code == 403

    def test_reading_the_log_is_itself_recorded(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        owner, owner_id = _session(served, "owner", role=None, administrator=True)

        owner.get("/admin/api/access/decisions")

        (entry,) = _recorded(served, "access_list_decisions")
        assert (entry.principal_id, entry.outcome, entry.determining) == (owner_id, "allow", ("administrator-floor",))


class TestRetention:
    @pytest.mark.verifies("REQ@1796315253.7iFWyP9")
    def test_entries_older_than_the_retention_are_removed_and_newer_ones_kept(self, tmp_path: Path) -> None:
        served = serving_accounts(tmp_path)
        with frozen_now(NOW):
            browser, ada_id = _session(served, "ada", role=READER)
            browser.get("/api/entities")
            browser.post("/api/entities", json={}, headers=served.page_headers)
        with frozen_now(NOW + 200 * _DAY):
            # A new login: the session of 200 days ago is long gone.
            later = served.client()
            served.log_in(later, "ada")
            later.get("/api/entities")
            later.post("/api/entities", json={}, headers=served.page_headers)

        dropped = _log(served).drop_before(NOW + 200 * _DAY - 180 * _DAY)

        kept = [entry for entry in _log(served).decisions().items if entry.principal_id == ada_id]
        assert dropped >= 2
        assert {entry.at for entry in kept} == {NOW + 200 * _DAY}
        assert {count.day for count in _log(served).read_counts(since_day=0).items} == {day_of(NOW + 200 * _DAY)}

    def test_the_default_retention_is_180_days_and_is_a_setting(self) -> None:
        from src.config.auth_settings import auth_settings_from

        assert auth_settings_from({}).decision_log_retention_days == 180
        assert auth_settings_from({"decision_log_retention_days": 30}).decision_log_retention_days == 30

    def test_the_file_is_readable_by_its_owner_only(self, tmp_path: Path) -> None:
        import stat

        served = serving_accounts(tmp_path)

        assert stat.S_IMODE(_log(served).path.stat().st_mode) == 0o600
