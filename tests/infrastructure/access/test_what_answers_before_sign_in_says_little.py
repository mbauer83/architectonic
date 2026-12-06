"""What answers before sign-in tells a stranger nothing it need not, and a monitor what it asks. [E15]

Small items of the exposure walk: the server named itself, refusals named the settings that would change
them, a search engine was not asked to leave the sign-in page out, and `HEAD /health` answered 404.
"""

from __future__ import annotations

from pathlib import Path

from fastapi.testclient import TestClient

from src.infrastructure.backend.arch_backend import server_config
from src.infrastructure.backend.arch_backend_app import _build_app
from tests.support.access_fixtures import serving_accounts


def test_the_server_does_not_name_itself() -> None:
    assert server_config(_build_app(), host="127.0.0.1", port=8000).server_header is False


def test_a_refused_name_is_not_told_which_setting_admits_it() -> None:
    answered = TestClient(_build_app(), base_url="http://attacker.example:8000").get("/health")

    assert answered.status_code == 421 and "ARCH_" not in answered.text


def test_a_missing_single_sign_on_names_no_setting(tmp_path: Path) -> None:
    answered = serving_accounts(tmp_path).client().get("/api/access/sso/login")

    assert answered.status_code == 409 and "auth." not in answered.text


def test_no_response_is_to_be_listed_by_a_search_engine(tmp_path: Path) -> None:
    browser = serving_accounts(tmp_path).client()

    for path in ("/health", "/api/access/me", "/api/entities", "/"):
        assert browser.get(path).headers["x-robots-tag"] == "noindex, nofollow", path


def test_the_built_application_asks_every_crawler_to_stay_away() -> None:
    robots = Path(__file__).resolve().parents[3] / "tools" / "gui" / "public" / "robots.txt"

    assert robots.read_text(encoding="utf-8").splitlines() == ["User-agent: *", "Disallow: /"]


def test_a_monitor_may_ask_for_the_health_check_by_head(tmp_path: Path) -> None:
    answered = serving_accounts(tmp_path).client().head("/health")

    assert answered.status_code == 200
