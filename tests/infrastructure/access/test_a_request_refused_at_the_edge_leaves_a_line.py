"""A request refused before the application sees it leaves one line in the log, with why and from where. [E11]

The request log sits inside authentication and the server's access log is off, so a request the host guard,
the client networks, authentication, the body limit or the limits before sign-in refused left no trace:
token guessing and scanning were invisible in the product's own log.
"""

from __future__ import annotations

import logging
from dataclasses import replace
from pathlib import Path

import pytest

from src.config.limits_settings import limits_settings_from
from src.infrastructure.backend import edge_refusals
from src.infrastructure.rest.rate_limits import RateLimits, install_rate_limits
from src.infrastructure.rest.request_counters import InProcessCounters
from tests.support.access_fixtures import ServedAccounts, serving_accounts

_STRANGER = "203.0.113.9"


def _lines(caplog: pytest.LogCaptureFixture) -> list[str]:
    return [record.getMessage() for record in caplog.records if record.name == edge_refusals.logger.name]


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path, client_networks=["10.20.0.0/16"])


def test_a_request_without_a_credential(served: ServedAccounts, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        assert served.client().get("/api/entities").status_code == 401

    assert _lines(caplog) == ["Refused: status=401 reason=session method=GET path='/api/entities' client=10.20.1.5"]


def test_a_request_from_outside_the_client_networks(
    served: ServedAccounts, caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        assert served.client(address=_STRANGER).get("/api/entities").status_code == 403

    assert _lines(caplog) == [
        f"Refused: status=403 reason=client_network method=GET path='/api/entities' client={_STRANGER}",
    ]


def test_a_request_to_a_name_this_backend_does_not_serve(
    served: ServedAccounts, caplog: pytest.LogCaptureFixture,
) -> None:
    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        assert served.client(origin="http://attacker.example").get("/").status_code == 421

    assert _lines(caplog) == ["Refused: status=421 reason=host method=GET path='/' client=10.20.1.5"]


def test_a_body_larger_than_its_operation_reads(served: ServedAccounts, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        answered = served.client().post(
            "/api/access/session", content=b"x" * (1024 * 1024), headers=served.page_headers,
        )

    assert answered.status_code == 413
    assert _lines(caplog) == [
        "Refused: status=413 reason=request_too_large method=POST path='/api/access/session' client=10.20.1.5",
    ]


def test_a_request_over_a_limit_before_sign_in(served: ServedAccounts, caplog: pytest.LogCaptureFixture) -> None:
    limits = replace(limits_settings_from({}), address_sign_ins_per_minute=1)
    install_rate_limits(served.app, RateLimits(limits, InProcessCounters()))
    browser = served.client()
    wrong = {"login": "nobody", "password": "wrong"}
    browser.post("/api/access/session", json=wrong, headers=served.page_headers)

    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        answered = browser.post("/api/access/session", json=wrong, headers=served.page_headers)
        assert answered.status_code == 429

    assert _lines(caplog) == [
        "Refused: status=429 reason=address_sign_ins_per_minute method=POST path='/api/access/session' "
        "client=10.20.1.5",
    ]


def test_a_path_cannot_write_a_line_of_its_own(served: ServedAccounts, caplog: pytest.LogCaptureFixture) -> None:
    with caplog.at_level(logging.INFO, logger=edge_refusals.logger.name):
        served.client().get("/api/entities%0ARefused: status=200")

    assert len(_lines(caplog)) == 1 and "\n" not in _lines(caplog)[0]
