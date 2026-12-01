"""What an account allowed MCP clients to do, read and ended by its holder and by a system administrator. [G5]

One approval of a client is one grant: its code and every token issued from it since. A holder lists
their own grants and ends one, and the client's tokens stop working; a system administrator lists
everybody's, narrowed by account or client, and ends any. Another account's grant is not found. A grant
ended is written to the revocation journal, so restoring the store ends it again. Removing a client is
ending its grants: there is no client route.
"""

from __future__ import annotations

import shutil
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.client_grants import GRANT_ENDED, client_grants_of, end_client_grant
from src.application.identity.oauth_grants import (
    SCOPE_READ,
    SCOPE_WRITE,
    IssuedTokens,
    OAuthLifetimes,
    access_of,
    issue_code,
    redeem_code,
    rotate,
)
from src.application.identity.restoration import replay
from src.application.identity.tokens import mint_token
from src.domain.clock import epoch_seconds
from src.domain.identity.principal import PrincipalId
from src.domain.identity.token_scope import TokenScope
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account, identity_in

_OWN = "/api/access/oauth/grants"
_ANY = "/admin/api/access/oauth/grants"
_EDITOR = "https://editor.example/client.json"
_AGENT = "https://agent.example/client.json"
_RESOURCE = "https://arch.example.org/mcp/read"


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    served = serving_accounts(tmp_path)
    for login in ("ada", "ben"):
        account(served.identity, login)
    account(served.identity, "olga", administrator=True, role=None)
    return served


def _browser(served: ServedAccounts, login: str) -> Any:
    browser = served.client()
    assert served.log_in(browser, login).status_code == 200
    return browser


def _id(served: ServedAccounts, login: str) -> PrincipalId:
    with served.identity.store.reading() as view:
        found = view.account_by_login(login)
    assert found is not None
    return found.id


def _approved(
    served: ServedAccounts, login: str, client: str = _EDITOR, scopes: tuple[str, ...] = (SCOPE_READ,),
) -> IssuedTokens:
    now = epoch_seconds()
    code = issue_code(
        served.identity, client_id=client, client_name=f"Client at {client}", principal_id=_id(served, login),
        scopes=scopes, resource=_RESOURCE, code_challenge="c" * 43, redirect_uri="http://127.0.0.1:7777/cb",
        redirect_uri_provided_explicitly=True, now=now,
    )
    return redeem_code(served.identity, code, client_id=client, lifetimes=OAuthLifetimes(), now=now)


def _works(served: ServedAccounts, issued: IssuedTokens) -> bool:
    return access_of(served.identity, issued.access_token, engagement=ENGAGEMENT, now=epoch_seconds()) is not None


def _items(answer: Any) -> list[dict[str, Any]]:
    assert answer.status_code == 200, answer.text
    return list(answer.json()["items"])


def test_the_holder_lists_their_own_grants_with_what_each_allows(served: ServedAccounts) -> None:
    _approved(served, "ada", _EDITOR, (SCOPE_READ, SCOPE_WRITE))
    _approved(served, "ada", _AGENT)
    _approved(served, "ben", _AGENT)

    listed = _items(_browser(served, "ada").get(_OWN))

    assert sorted(grant["client_id"] for grant in listed) == [_AGENT, _EDITOR]
    [editor] = [grant for grant in listed if grant["client_id"] == _EDITOR]
    assert editor["client_name"] == f"Client at {_EDITOR}"
    assert editor["scopes"] == [SCOPE_READ, SCOPE_WRITE] and editor["resource"] == _RESOURCE
    assert editor["usable_until"] > editor["approved_at"]


def test_a_rotated_grant_is_still_one_grant(served: ServedAccounts) -> None:
    issued = _approved(served, "ada")
    rotate(served.identity, issued.refresh_token, client_id=_EDITOR, scopes=None, lifetimes=OAuthLifetimes(),
           now=epoch_seconds())

    assert len(_items(_browser(served, "ada").get(_OWN))) == 1


def test_ending_a_grant_stops_the_clients_tokens_and_drops_it_from_the_list(served: ServedAccounts) -> None:
    editor, agent = _approved(served, "ada", _EDITOR), _approved(served, "ada", _AGENT)
    ada = _browser(served, "ada")
    [of_editor] = [grant for grant in _items(ada.get(_OWN)) if grant["client_id"] == _EDITOR]

    ended = ada.delete(f"{_OWN}/{of_editor['id']}", headers=served.page_headers)

    assert ended.status_code == 204, ended.text
    assert not _works(served, editor) and _works(served, agent)
    assert [grant["client_id"] for grant in _items(ada.get(_OWN))] == [_AGENT]


def test_another_accounts_grant_is_not_found_and_stays(served: ServedAccounts) -> None:
    bens = _approved(served, "ben")
    [of_ben] = client_grants_of(served.identity, _id(served, "ben"), now=epoch_seconds())
    ada = _browser(served, "ada")

    refused = ada.delete(f"{_OWN}/{of_ben.id}", headers=served.page_headers)
    unknown = ada.delete(f"{_OWN}/0000", headers=served.page_headers)

    assert refused.status_code == unknown.status_code == 404
    assert refused.json()["detail"]["code"] == unknown.json()["detail"]["code"]
    assert _works(served, bens)


def test_a_token_neither_reads_nor_ends_its_owners_grants(served: ServedAccounts) -> None:
    issued = _approved(served, "ada")
    [grant] = client_grants_of(served.identity, _id(served, "ada"), now=epoch_seconds())
    scope = TokenScope(engagements=frozenset({ENGAGEMENT}), write=True)
    text = mint_token(served.identity, _id(served, "ada"), name="agent", scope=scope, now=epoch_seconds()).text
    agent, token = served.client(), {"Authorization": f"Bearer {text}"}

    answers = [agent.get(_OWN, headers=token), agent.delete(f"{_OWN}/{grant.id}", headers=token)]

    assert [answer.status_code for answer in answers] == [403, 403], [answer.text for answer in answers]
    assert _works(served, issued)


def test_a_system_administrator_lists_everybodys_narrowed_by_account_or_client(served: ServedAccounts) -> None:
    _approved(served, "ada", _EDITOR)
    _approved(served, "ada", _AGENT)
    _approved(served, "ben", _AGENT)
    olga = _browser(served, "olga")

    everybody = _items(olga.get(_ANY))
    of_ada = _items(olga.get(_ANY, params={"account": _id(served, "ada")}))
    to_agent = _items(olga.get(_ANY, params={"client": _AGENT}))

    assert sorted((grant["account_login"], grant["client_id"]) for grant in everybody) == [
        ("ada", _AGENT), ("ada", _EDITOR), ("ben", _AGENT),
    ]
    assert {grant["account_login"] for grant in of_ada} == {"ada"} and len(of_ada) == 2
    assert {grant["client_id"] for grant in to_agent} == {_AGENT} and len(to_agent) == 2


def test_a_system_administrator_ends_anyones_and_nobody_else_may(served: ServedAccounts) -> None:
    bens = _approved(served, "ben")
    [of_ben] = client_grants_of(served.identity, _id(served, "ben"), now=epoch_seconds())

    refused = [_browser(served, "ada").get(_ANY), _browser(served, "ada").delete(
        f"{_ANY}/{of_ben.id}", headers=served.page_headers,
    )]
    assert [answer.status_code for answer in refused] == [403, 403]
    assert _works(served, bens)

    ended = _browser(served, "olga").delete(f"{_ANY}/{of_ben.id}", headers=served.page_headers)

    assert ended.status_code == 204, ended.text
    assert not _works(served, bens)


def test_an_ended_grant_is_journalled_and_ended_again_over_a_backup(tmp_path: Path) -> None:
    """A store copied back from before the grant was ended holds it as usable; replaying the journal over
    that store ends it again."""
    served = serving_accounts(tmp_path)
    account(served.identity, "ada")
    _approved(served, "ada")
    ada = _id(served, "ada")
    [grant] = client_grants_of(served.identity, ada, now=epoch_seconds())
    backup = tmp_path / "backup"
    shutil.copytree(tmp_path / "identity", backup)
    end_client_grant(served.identity, grant.id, on_behalf_of=None, now=epoch_seconds())
    [entry] = [entry for entry in served.identity.journal.entries() if entry.kind == GRANT_ENDED]
    assert (entry.subject["grant"], entry.subject["account"]) == (grant.id, ada)

    served.identity.store.close()  # type: ignore[attr-defined]
    shutil.rmtree(tmp_path / "identity")
    shutil.copytree(backup, tmp_path / "identity")
    copied = identity_in(tmp_path)
    assert client_grants_of(copied, ada, now=epoch_seconds()), "the backup holds it as usable"
    with copied.store.writing() as change:
        replay(change, copied.journal.entries())

    assert client_grants_of(copied, ada, now=epoch_seconds()) == ()
