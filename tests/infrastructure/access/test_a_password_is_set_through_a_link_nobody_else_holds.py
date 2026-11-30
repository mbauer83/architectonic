"""Password links over the REST surface (I-23): an administrator causes a link to exist and never learns a
password; the holder of the account sets it; and nothing a stranger can ask says whether a name is an account.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.accounts import create_account
from src.application.identity.tokens import mint_token
from src.application.mail import Delivery, Message
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.rest.routers.access_password_links import LINK_HEADER
from tests.support.access_fixtures import ENGAGEMENT, ORIGIN, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, PASSWORD, account, account_sharing_an_address
from tests.support.identity_provider import TestProvider

NEW_PASSWORD = "nine amber lanterns over the weir"
_LINK = "/api/access/password-link"
_RESETS = "/api/access/password-resets"
_SECRET = re.compile(r"/access/set-password#(arch_pwl_[A-Za-z0-9_-]+)")


@dataclass
class _Outbox:
    """A mailer that keeps what it was given, or refuses it."""

    sends: bool = True
    refusing: str | None = None
    sent: list[tuple[str, Message]] = field(default_factory=list)

    def send(self, to: str, message: Message) -> Delivery:
        if self.refusing is not None:
            return Delivery(False, self.refusing)
        self.sent.append((to, message))
        return Delivery(True)

    def secret(self) -> str:
        found = _SECRET.search(self.sent[-1][1].body)
        assert found is not None, self.sent[-1][1].body
        return found[1]


def _administrator(served: ServedAccounts) -> Any:
    account(served.identity, "olga", administrator=True, role=None)
    browser = served.client()
    assert served.log_in(browser, "olga").status_code == 200
    return browser


def _ask(browser: Any, served: ServedAccounts, account_id: str, **body: Any) -> Any:
    return browser.post(
        f"/admin/api/access/accounts/{account_id}/password-links", json=body, headers=served.page_headers,
    )


def _redeem(served: ServedAccounts, secret: str, password: str = NEW_PASSWORD) -> Any:
    return served.client().put(_LINK, json={"link": secret, "password": password}, headers=served.page_headers)


class TestWithoutAMailServer:
    @pytest.fixture
    def served(self, tmp_path: Path) -> ServedAccounts:
        return serving_accounts(tmp_path)

    def test_the_administrator_is_shown_the_link_once_and_the_holder_sets_the_password(
        self, served: ServedAccounts,
    ) -> None:
        olga = _administrator(served)
        ada = create_account(served.identity, login="ada", password=None, actor="test", now=NOW)

        asked = _ask(olga, served, ada.id)

        assert asked.status_code == 201, asked.text
        answer = asked.json()
        assert (answer["kind"], answer["delivery"], answer["reason"]) == ("invite", "shown", None)
        assert answer["link"].startswith(f"{ORIGIN}/access/set-password#arch_pwl_")
        secret = answer["link"].partition("#")[2]

        stranger = served.client()
        greeted = stranger.get(_LINK, headers={LINK_HEADER: secret})
        assert greeted.status_code == 200 and greeted.json() == {"kind": "invite", "login": "ada"}
        assert _redeem(served, secret).status_code == 204
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 200

    def test_a_link_works_once_and_a_used_one_answers_as_an_unknown_one(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        secret = _ask(olga, served, ada.id).json()["link"].partition("#")[2]
        assert _redeem(served, secret).status_code == 204

        again = _redeem(served, secret, "twelve quiet barges at noon")
        never = _redeem(served, "arch_pwl_" + "A" * 43)

        assert again.status_code == never.status_code == 404
        assert [again.json()["detail"][key] for key in ("code", "message")] == [
            never.json()["detail"][key] for key in ("code", "message")
        ]
        assert served.client().get(_LINK, headers={LINK_HEADER: secret}).status_code == 404
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 200

    def test_an_account_with_a_password_gets_a_reset_and_keeps_working_until_it_is_used(
        self, served: ServedAccounts,
    ) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        adas = served.client()
        assert served.log_in(adas, "ada").status_code == 200

        answer = _ask(olga, served, ada.id).json()

        assert answer["kind"] == "reset"
        assert adas.get("/api/access/me").json()["authenticated"] is True
        assert _redeem(served, answer["link"].partition("#")[2]).status_code == 204
        assert adas.get("/api/access/me").json()["authenticated"] is False
        assert served.log_in(served.client(), "ada", PASSWORD).status_code == 401

    def test_signing_out_ends_the_sessions_and_the_old_password_at_once(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        adas = served.client()
        assert served.log_in(adas, "ada").status_code == 200

        assert _ask(olga, served, ada.id, sign_out=True).status_code == 201

        assert adas.get("/api/access/me").json()["authenticated"] is False
        assert served.log_in(served.client(), "ada", PASSWORD).status_code == 401

    def test_a_password_that_is_refused_names_the_field_and_leaves_the_link_usable(
        self, served: ServedAccounts,
    ) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        secret = _ask(olga, served, ada.id).json()["link"].partition("#")[2]

        refused = _redeem(served, secret, "short")

        assert refused.status_code == 422
        assert refused.json()["detail"]["details"]["field_errors"][0]["field"] == "password"
        assert _redeem(served, secret).status_code == 204

    def test_only_a_system_administrator_asks_and_only_from_a_session(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        bo = account(served.identity, "bo")
        bos = served.client()
        assert served.log_in(bos, "bo").status_code == 200
        olga_id = olga.get("/api/access/me").json()["principal"]["id"]
        token = mint_token(
            served.identity, olga_id, name="ci", scope=TokenScope(frozenset({ENGAGEMENT}), write=True), now=NOW,
        )

        by_a_colleague = _ask(bos, served, ada.id)
        by_a_token = served.client().post(
            f"/admin/api/access/accounts/{bo.id}/password-links", json={},
            headers={"Authorization": f"Bearer {token.text}"},
        )
        by_nobody = _ask(served.client(), served, ada.id)

        assert (by_a_colleague.status_code, by_a_token.status_code, by_nobody.status_code) == (403, 403, 401)
        assert served.log_in(served.client(), "ada").status_code == 200

    def test_an_account_that_does_not_exist_is_not_found(self, served: ServedAccounts) -> None:
        assert _ask(_administrator(served), served, "acc_none").status_code == 404

    def test_asking_for_a_reset_sends_nothing_and_answers_as_everywhere(self, served: ServedAccounts) -> None:
        account(served.identity, "ada")

        answered = served.client().post(_RESETS, json={"login": "ada"}, headers=served.page_headers)

        assert answered.status_code == 200 and answered.json() == {"delivery": "none"}
        with served.identity.store.reading() as view:
            assert view.password_links_of(view.account_by_login("ada").id) == ()  # type: ignore[union-attr]

    def test_the_set_password_route_for_another_account_is_gone(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")

        tried = olga.put(
            f"/admin/api/access/accounts/{ada.id}/password", json={"password": NEW_PASSWORD},
            headers=served.page_headers,
        )

        assert tried.status_code in (404, 405)
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 401

    def test_a_changing_request_from_another_origin_is_refused(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        secret = _ask(olga, served, ada.id).json()["link"].partition("#")[2]
        elsewhere = {**served.page_headers, "Origin": "http://evil.example"}

        refused = served.client().put(_LINK, json={"link": secret, "password": NEW_PASSWORD}, headers=elsewhere)

        assert refused.status_code == 403
        assert _redeem(served, secret).status_code == 204


class TestWithAMailServer:
    @pytest.fixture
    def outbox(self) -> _Outbox:
        return _Outbox()

    @pytest.fixture
    def served(self, tmp_path: Path, outbox: _Outbox) -> ServedAccounts:
        return serving_accounts(tmp_path, mailer=outbox)

    def test_the_link_goes_to_the_holder_and_the_administrator_never_sees_it(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        olga = _administrator(served)
        ada = create_account(
            served.identity, login="ada", password=None, email="ada@example.org", actor="test", now=NOW,
        )

        asked = _ask(olga, served, ada.id)

        assert asked.status_code == 201, asked.text
        assert (asked.json()["delivery"], asked.json()["link"]) == ("sent", None)
        assert "arch_pwl_" not in asked.text
        [(to, message)] = outbox.sent
        assert to == "ada@example.org" and "ada" in message.body and "72 hours" in message.body
        assert _redeem(served, outbox.secret()).status_code == 204
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 200

    def test_a_message_the_server_did_not_take_is_reported_without_the_link(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        outbox.refusing = "The mail server refused the address."

        answer = _ask(olga, served, ada.id).json()

        assert (answer["delivery"], answer["reason"], answer["link"]) == (
            "not_sent", "The mail server refused the address.", None,
        )

    def test_an_account_without_an_address_is_refused_before_anything_changes(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        olga = _administrator(served)
        ada = create_account(served.identity, login="ada", password=PASSWORD, actor="test", now=NOW)
        adas = served.client()
        assert served.log_in(adas, "ada").status_code == 200

        refused = _ask(olga, served, ada.id, sign_out=True)

        assert refused.status_code == 409 and outbox.sent == []
        assert adas.get("/api/access/me").json()["authenticated"] is True

    def test_a_reset_asked_from_the_login_page_reaches_the_holder(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        account(served.identity, "ada")

        answered = served.client().post(_RESETS, json={"login": " ADA "}, headers=served.page_headers)

        assert answered.status_code == 200 and answered.json() == {"delivery": "mail"}
        [(to, message)] = outbox.sent
        assert to == "ada@example.org" and "1 hour" in message.body
        # Asking ends nothing: a stranger who types a name locks nobody out.
        assert served.log_in(served.client(), "ada").status_code == 200
        assert _redeem(served, outbox.secret()).status_code == 204
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 200

    def test_the_answer_does_not_say_whether_the_name_is_an_account(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        account(served.identity, "ada")
        stranger = served.client()

        known = stranger.post(_RESETS, json={"login": "ada"}, headers=served.page_headers)
        unknown = stranger.post(_RESETS, json={"login": "nobody"}, headers=served.page_headers)

        assert (known.status_code, known.content, known.headers.get("set-cookie")) == (
            unknown.status_code, unknown.content, unknown.headers.get("set-cookie"),
        )
        assert [to for to, _ in outbox.sent] == ["ada@example.org"]

    def test_one_account_is_sent_one_reset_however_often_it_is_asked(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        account(served.identity, "ada")
        stranger = served.client()

        for _ in range(5):
            assert stranger.post(_RESETS, json={"login": "ada"}, headers=served.page_headers).status_code == 200

        assert len(outbox.sent) == 1
        assert _redeem(served, outbox.secret()).status_code == 204

    def test_no_reset_goes_to_an_account_that_is_disabled_or_has_no_password_of_its_own(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        olga = _administrator(served)
        ada = account(served.identity, "ada")
        create_account(
            served.identity, login="sso", password=None, email="sso@example.org", actor="test", now=NOW,
        )
        disabled = olga.patch(
            f"/admin/api/access/accounts/{ada.id}", json={"state": "disabled"}, headers=served.page_headers,
        )
        assert disabled.status_code == 200

        for login in ("ada", "sso"):
            assert served.client().post(_RESETS, json={"login": login}, headers=served.page_headers).status_code == 200

        assert outbox.sent == []

    def test_a_mail_server_that_fails_does_not_change_the_answer(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        account(served.identity, "ada")
        outbox.refusing = "down"

        answered = served.client().post(_RESETS, json={"login": "ada"}, headers=served.page_headers)

        assert answered.status_code == 200 and answered.json() == {"delivery": "mail"}


_ISSUER = "https://id.example"


def _through_the_provider(served: ServedAccounts, login: str, *, password: str | None = None) -> Any:
    """An account as a first login through the identity provider leaves it."""
    made = create_account(
        served.identity, login=login, password=password, email=f"{login}@example.org", actor="test", now=NOW,
    )
    with served.identity.store.writing() as change:
        change.link_external(_ISSUER, f"subject-of-{login}", made.id, NOW)
    return made


class TestAnAccountThatComesThroughTheIdentityProvider:
    @pytest.fixture
    def outbox(self) -> _Outbox:
        return _Outbox()

    @pytest.fixture
    def served(self, tmp_path: Path, outbox: _Outbox) -> ServedAccounts:
        return serving_accounts(tmp_path, mailer=outbox)

    def test_is_shown_as_such_and_a_local_one_as_local(self, served: ServedAccounts) -> None:
        olga = _administrator(served)
        _through_the_provider(served, "sam")

        listed = {entry["login"]: entry for entry in olga.get("/admin/api/access/accounts").json()["items"]}

        assert (listed["sam"]["origin"], listed["sam"]["provider"]) == ("provider", _ISSUER)
        assert (listed["olga"]["origin"], listed["olga"]["provider"]) == ("local", None)

    def test_gets_no_link_from_an_administrator(self, served: ServedAccounts, outbox: _Outbox) -> None:
        olga = _administrator(served)
        sam = _through_the_provider(served, "sam")

        refused = _ask(olga, served, sam.id)

        assert refused.status_code == 409
        assert "identity provider" in refused.json()["detail"]["message"]
        assert outbox.sent == []
        with served.identity.store.reading() as view:
            assert view.password_links_of(sam.id) == ()

    def test_gets_no_reset_by_name_or_by_address(self, served: ServedAccounts, outbox: _Outbox) -> None:
        # Even one that somehow holds a password hash: the origin decides, not the absence of a hash.
        _through_the_provider(served, "sam", password=PASSWORD)

        for typed in ("sam", "sam@example.org"):
            assert served.client().post(_RESETS, json={"login": typed}, headers=served.page_headers).status_code == 200

        assert outbox.sent == []

    def test_does_not_log_in_with_a_password_even_where_one_is_stored(self, served: ServedAccounts) -> None:
        _through_the_provider(served, "sam", password=PASSWORD)
        account(served.identity, "ada")

        assert served.log_in(served.client(), "sam", PASSWORD).status_code == 401
        assert served.log_in(served.client(), "ada", PASSWORD).status_code == 200


class TestAskingByAddress:
    @pytest.fixture
    def outbox(self) -> _Outbox:
        return _Outbox()

    @pytest.fixture
    def served(self, tmp_path: Path, outbox: _Outbox) -> ServedAccounts:
        return serving_accounts(tmp_path, mailer=outbox)

    def test_a_reset_is_sent_to_the_account_the_address_belongs_to(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        account(served.identity, "ada")

        answered = served.client().post(_RESETS, json={"login": "ADA@Example.org"}, headers=served.page_headers)

        assert answered.status_code == 200 and answered.json() == {"delivery": "mail"}
        [(to, message)] = outbox.sent
        assert to == "ada@example.org" and "account ada " in message.body
        assert _redeem(served, outbox.secret()).status_code == 204
        assert served.log_in(served.client(), "ada", NEW_PASSWORD).status_code == 200

    def test_an_address_several_accounts_share_is_sent_nothing(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        create_account(served.identity, login="ada", password=PASSWORD, email="ada@example.org", actor="test", now=NOW)
        account_sharing_an_address(served.identity, "ada-admin", "ada@example.org")

        answered = served.client().post(_RESETS, json={"login": "ada@example.org"}, headers=served.page_headers)

        assert answered.status_code == 200 and outbox.sent == []

    def test_a_login_name_that_is_an_address_means_that_account(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        create_account(
            served.identity, login="bo@example.org", password=PASSWORD, email="bo.private@example.net", actor="test",
            now=NOW,
        )
        account(served.identity, "eve")

        served.client().post(_RESETS, json={"login": "bo@example.org"}, headers=served.page_headers)

        assert [to for to, _ in outbox.sent] == ["bo.private@example.net"]

    def test_a_login_name_that_is_another_accounts_address_is_sent_nothing(
        self, served: ServedAccounts, outbox: _Outbox,
    ) -> None:
        create_account(
            served.identity, login="cy@example.org", password=PASSWORD, email="cy.private@example.net",
            actor="test", now=NOW,
        )
        create_account(
            served.identity, login="dee", password=PASSWORD, email="cy@example.org", actor="test", now=NOW,
        )

        answered = served.client().post(_RESETS, json={"login": "cy@example.org"}, headers=served.page_headers)

        assert answered.status_code == 200 and outbox.sent == [], "neither is guessed"


class TestWherePasswordsAreForBreakGlassOnly:
    def test_no_link_is_made_and_none_is_redeemed(self, tmp_path: Path) -> None:
        outbox = _Outbox()
        served = serving_accounts(
            tmp_path, mailer=outbox, provider=TestProvider(), password_login="break_glass",
            break_glass_logins=["olga"],
        )
        olga = _administrator(served)
        ada = account(served.identity, "ada")

        asked = _ask(olga, served, ada.id)
        reset = served.client().post(_RESETS, json={"login": "olga"}, headers=served.page_headers)
        redeemed = _redeem(served, "arch_pwl_" + "A" * 43)

        assert (asked.status_code, reset.status_code, redeemed.status_code) == (409, 200, 409)
        assert reset.json() == {"delivery": "none"}
        assert outbox.sent == []
