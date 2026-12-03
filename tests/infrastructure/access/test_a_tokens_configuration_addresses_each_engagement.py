"""The configuration a token's page hands out reaches each engagement at its own address. [4b.4, 1.4]

A connection works in the engagement its address names. A deployment of one engagement is reached at its
origin, and its configuration is what it always was. One that serves several has no engagement at its
origin: a server configured there would be refused every call, so the configuration names one set of
servers for each engagement the token names, and the assurance mounts only under the engagement the
assurance store belongs to.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.identity.client_configuration import EngagementAddress, client_snippets
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.rest.routers import _served
from tests.support.access_fixtures import ENGAGEMENT, ORIGIN, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import account

_EVERYTHING = TokenScope(engagements=frozenset({"ENG-A", "ENG-B"}), write=True, assurance=True)


def _servers(snippets: Any, snippet_id: str) -> dict[str, Any]:
    [text] = [one.text if hasattr(one, "text") else one["text"] for one in snippets
              if (one.id if hasattr(one, "id") else one["id"]) == snippet_id]
    return dict(json.loads(text)["mcpServers"])


class TestTheConfiguration:
    def test_of_a_deployment_of_one_engagement_is_at_its_origin(self) -> None:
        snippets = client_snippets("https://arch.example", _EVERYTHING)

        over_http = _servers(snippets, "mcp-http")
        assert set(over_http) == {"arch-repo-read", "arch-repo-write", "arch-assurance-read", "arch-assurance-write"}
        assert over_http["arch-repo-read"]["url"] == "https://arch.example/mcp/read"
        assert _servers(snippets, "mcp-stdio")["arch-repo-read"]["env"]["ARCH_MCP_BACKEND_URL"] == "https://arch.example"

    @pytest.mark.verifies("REQ@1796315253.A7OpqmJ")
    def test_of_several_names_each_engagement_at_its_own_address(self) -> None:
        addresses = (
            EngagementAddress("ENG-A", "https://arch.example/e/ENG-A"),
            EngagementAddress("ENG-B", "https://arch.example/e/ENG-B"),
        )

        snippets = client_snippets("https://arch.example", _EVERYTHING, engagements=addresses)

        over_http, bridged = _servers(snippets, "mcp-http"), _servers(snippets, "mcp-stdio")
        assert over_http["arch-repo-write-ENG-B"]["url"] == "https://arch.example/e/ENG-B/mcp/write"
        assert bridged["arch-repo-read-ENG-A"]["env"]["ARCH_MCP_BACKEND_URL"] == "https://arch.example/e/ENG-A"
        assert not [url for url in (server["url"] for server in over_http.values()) if "/e/" not in url]
        assert {name for name in over_http if "assurance" in name} == {
            "arch-assurance-read-ENG-A", "arch-assurance-write-ENG-A",
            "arch-assurance-read-ENG-B", "arch-assurance-write-ENG-B",
        }, "the assurance store is reached under each engagement, which separates its items (7.5)"
        [rest] = [one.text for one in snippets if one.id == "rest"]
        assert "https://arch.example/e/ENG-A/api/stats" in rest

    def test_of_several_configures_no_server_where_none_the_token_names_is_served(self) -> None:
        snippets = client_snippets("https://arch.example", _EVERYTHING, engagements=())

        assert _servers(snippets, "mcp-http") == {} and _servers(snippets, "mcp-stdio") == {}

    def test_never_holds_the_token(self) -> None:
        addresses = (EngagementAddress("ENG-A", "https://arch.example/e/ENG-A"),)

        text = "".join(one.text for one in client_snippets("https://arch.example", _EVERYTHING, engagements=addresses))

        assert "arch_pat_" not in text and "${ARCH_TOKEN}" in text


@pytest.fixture
def served(tmp_path: Path) -> ServedAccounts:
    return serving_accounts(tmp_path / "accounts")


def _configuration(served: ServedAccounts, engagements: set[str]) -> list[dict[str, Any]]:
    account(served.identity, "ada")
    browser = served.client()
    assert served.log_in(browser, "ada").status_code == 200
    made = browser.post(
        "/api/access/tokens", headers=served.page_headers,
        json={"name": "agent", "engagements": sorted(engagements), "write": True},
    )
    assert made.status_code == 201, made.text
    answer = browser.get(f"/api/access/tokens/{made.json()['record']['id']}/client-configuration")
    assert answer.status_code == 200, answer.text
    return list(answer.json()["snippets"])


class TestTheTokenPage:
    def test_addresses_the_origin_where_one_engagement_is_served(self, served: ServedAccounts, tmp_path: Path) -> None:
        _serve(tmp_path, ENGAGEMENT)

        over_http = _servers(_configuration(served, {ENGAGEMENT}), "mcp-http")

        assert over_http["arch-repo-read"]["url"] == f"{ORIGIN}/mcp/read"

    def test_addresses_each_served_engagement_the_token_names(self, served: ServedAccounts, tmp_path: Path) -> None:
        _serve(tmp_path, ENGAGEMENT, "ENG-OTHER", "ENG-UNNAMED")

        over_http = _servers(_configuration(served, {ENGAGEMENT, "ENG-OTHER", "ENG-GONE"}), "mcp-http")

        assert over_http[f"arch-repo-write-{ENGAGEMENT}"]["url"] == f"{ORIGIN}/e/{ENGAGEMENT}/mcp/write"
        assert over_http["arch-repo-read-ENG-OTHER"]["url"] == f"{ORIGIN}/e/ENG-OTHER/mcp/read"
        assert not [name for name in over_http if "UNNAMED" in name or "GONE" in name]


def _serve(tmp_path: Path, *names: str) -> None:
    _served.serve_none()
    for name in names:
        root = tmp_path / "engagements" / name / "architecture-repository"
        root.mkdir(parents=True)
        _served.serve(_served.ServedEngagement(name, None, root), beside_the_others=True)  # type: ignore[arg-type]
