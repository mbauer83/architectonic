"""A forwarding header is read by `ClientNetworks` and by nothing in front of it.

Old behaviour: the server was configured with uvicorn's default `proxy_headers`, which trusts the loopback.
For a connection from 127.0.0.1 uvicorn replaced the peer address with whatever `X-Forwarded-For` said before
the application saw the request, so with `auth.trusted_proxies: []` a loopback peer was taken for any address
it named: inside `auth.client_networks` when it was not, and under another address in the login throttle and
the token's last-used record.

The application-level tests of the header (`test_a_request_is_admitted_as_someone_or_refused`) pass either
way, because they hand the application a peer directly. So this serves the application with the product's own
server configuration and connects over the loopback.
"""

from __future__ import annotations

from pathlib import Path

import httpx

from src.infrastructure.backend.arch_backend import server_config
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import PASSWORD, account
from tests.support.served_over_a_socket import served_over_a_socket

_OFFICE = ["10.20.0.0/16"]
_FROM_THE_OFFICE = {"X-Forwarded-For": "10.20.1.5"}


def _login(base_url: str, origin_headers: dict[str, str], **headers: str) -> httpx.Response:
    return httpx.post(
        f"{base_url}/api/access/session", json={"login": "ada", "password": PASSWORD},
        headers={**origin_headers, **headers}, timeout=20,
    )


def test_a_loopback_peer_does_not_choose_its_address_where_no_proxy_is_declared(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path, client_networks=_OFFICE)
    account(served.identity, "ada")

    with served_over_a_socket(served.app, configured=server_config) as backend:
        refused = _login(backend, served.page_headers, **_FROM_THE_OFFICE)

    assert refused.status_code == 403, refused.text
    assert refused.json()["detail"]["details"]["reason_code"] == "client_network"


def test_a_declared_loopback_proxy_is_still_believed(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path, client_networks=_OFFICE, trusted_proxies=["127.0.0.1"])
    account(served.identity, "ada")

    with served_over_a_socket(served.app, configured=server_config) as backend:
        admitted = _login(backend, served.page_headers, **_FROM_THE_OFFICE)
        elsewhere = _login(backend, served.page_headers, **{"X-Forwarded-For": "203.0.113.9"})

    assert admitted.status_code == 200, admitted.text
    assert elsewhere.status_code == 403, elsewhere.text
