"""A deployment served over HTTPS tells the browser to use nothing else (HSTS). [E9]

Without it, a first visit typed as `http://` could be held on plain HTTP by anyone on the path. The header is
sent where accounts are served over the declared transport `https`, on every response, refusals included;
over plain HTTP it would be ignored by the browser and is not sent.
"""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.backend.security_headers import STRICT_TRANSPORT
from tests.support.access_fixtures import serving_accounts

ORIGIN = "https://localhost:8443"


@pytest.mark.parametrize("path", ["/health", "/api/entities", "/.well-known/oauth-authorization-server"])
def test_every_response_over_https_carries_it(tmp_path: Path, path: str) -> None:
    served = serving_accounts(tmp_path, transport="https", public_origin=ORIGIN)

    answered = served.client().get(path)

    assert answered.headers["strict-transport-security"] == STRICT_TRANSPORT
    assert int(STRICT_TRANSPORT.removeprefix("max-age=")) >= 180 * 86400


def test_a_deployment_over_plain_http_does_not_send_it(tmp_path: Path) -> None:
    served = serving_accounts(tmp_path)

    assert "strict-transport-security" not in served.client().get("/health").headers


def test_a_single_user_installation_does_not_send_it() -> None:
    answered = TestClient(_build_app(), base_url="http://localhost:8000").get("/health")

    assert "strict-transport-security" not in answered.headers
