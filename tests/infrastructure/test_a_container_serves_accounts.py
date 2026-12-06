"""The compose deployment serves accounts, configured from `.env` (acceptance D.4, D.6; row 9.3).

Old behaviour: `docker-compose.yml` ran the backend without sign-in and opted in to a remote bind with
`--allow-remote-without-auth`, leaving the network as the only access boundary. It now serves accounts:
`ARCH_AUTH_MODE` defaults to `required`, and the entrypoint's settings step writes the mode, the transport,
the public origin and the address settings from `.env` into the live settings document — each only when
stated, so a mounted settings document that says it all is left alone.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml  # type: ignore[import-untyped]

from src.config.allowed_hosts import ENV_ALLOWED_HOSTS, allowed_hosts
from src.config.auth_settings import auth_settings_from
from tests.support.container_settings_step import remote_without_auth_flag, run_settings_step, settings_step_refusal
from tests.support.source_paths import REPO_ROOT

_TEMPLATE = yaml.safe_load((REPO_ROOT / "config" / "settings.server.yaml").read_text(encoding="utf-8"))
_COMPOSE = yaml.safe_load((REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8"))
_INTRANET = {
    "ARCH_AUTH_MODE": "required", "ARCH_AUTH_TRANSPORT": "http",
    "ARCH_PUBLIC_ORIGIN": "http://arch.intranet.example:8000", "ARCH_TRUSTED_PROXIES": "172.30.53.10",
}


def test_the_intranet_values_make_a_settings_document_the_backend_accepts(tmp_path: Path) -> None:
    live = run_settings_step(tmp_path / "settings.yaml", _TEMPLATE, _INTRANET)

    settings = auth_settings_from(live["auth"])
    assert (settings.required, settings.transport, settings.public_origin) == (
        True, "http", "http://arch.intranet.example:8000",
    )
    assert settings.trusted_proxies == ("172.30.53.10",)
    assert live["auth"]["identity_store"] == _TEMPLATE["auth"]["identity_store"], "the template's own keys stay"


def test_nothing_stated_leaves_the_settings_document_as_it_is(tmp_path: Path) -> None:
    mounted = {"auth": {"mode": "required", "transport": "https", "public_origin": "https://arch.example.org"}}

    assert run_settings_step(tmp_path / "settings.yaml", mounted, {})["auth"] == mounted["auth"]


def test_several_networks_are_read_as_a_list(tmp_path: Path) -> None:
    stated = {**_INTRANET, "ARCH_CLIENT_NETWORKS": "10.20.0.0/16, 10.99.0.0/24"}

    live = run_settings_step(tmp_path / "settings.yaml", _TEMPLATE, stated)

    assert live["auth"]["client_networks"] == ["10.20.0.0/16", "10.99.0.0/24"]


def test_the_trusted_proxy_is_the_address_compose_gives_caddy() -> None:
    caddy = _COMPOSE["services"]["caddy"]["networks"]["default"]["ipv4_address"]
    app = _COMPOSE["services"]["app"]["environment"]

    assert caddy == "${ARCH_CADDY_ADDRESS:-172.30.53.10}"
    assert app["ARCH_TRUSTED_PROXIES"] == "${ARCH_TRUSTED_PROXIES:-" + caddy + "}"


def test_with_accounts_a_missing_public_origin_stops_the_start_and_names_the_variable(tmp_path: Path) -> None:
    """Compose no longer refuses the whole file for it (`:?`): the way back without accounts needs none."""
    said = settings_step_refusal(
        tmp_path / "settings.yaml", _TEMPLATE, {"ARCH_AUTH_MODE": "required", "ARCH_AUTH_TRANSPORT": "http"},
    )

    assert "ARCH_PUBLIC_ORIGIN" in said and "ARCH_ALLOW_REMOTE_WITHOUT_AUTH" in said
    assert "ARCH_PUBLIC_ORIGIN:?" not in (REPO_ROOT / "docker-compose.yml").read_text(encoding="utf-8")


def test_without_accounts_no_public_origin_is_needed(tmp_path: Path) -> None:
    live = run_settings_step(tmp_path / "settings.yaml", _TEMPLATE, {"ARCH_AUTH_MODE": "none"})

    assert auth_settings_from(live["auth"]).required is False


@pytest.mark.parametrize(
    ("stated", "flag"),
    [
        ({"ARCH_AUTH_MODE": "none", "ARCH_ALLOW_REMOTE_WITHOUT_AUTH": "true"}, "--allow-remote-without-auth"),
        ({"ARCH_AUTH_MODE": "none"}, ""),
        ({"ARCH_AUTH_MODE": "none", "ARCH_ALLOW_REMOTE_WITHOUT_AUTH": "false"}, ""),
        ({"ARCH_AUTH_MODE": "required", "ARCH_ALLOW_REMOTE_WITHOUT_AUTH": "true"}, ""),
        ({"ARCH_ALLOW_REMOTE_WITHOUT_AUTH": "true"}, ""),
    ],
)
def test_the_backend_serves_beyond_the_loopback_without_accounts_only_where_both_are_stated(
    stated: dict[str, str], flag: str,
) -> None:
    assert remote_without_auth_flag(stated) == flag


def test_compose_states_the_way_back_and_keeps_three_log_files_of_ten_megabytes() -> None:
    app = _COMPOSE["services"]["app"]

    assert app["environment"]["ARCH_ALLOW_REMOTE_WITHOUT_AUTH"] == "${ARCH_ALLOW_REMOTE_WITHOUT_AUTH:-false}"
    assert app["logging"]["options"] == {"max-size": "10m", "max-file": "3"}


def test_an_intranet_without_a_dns_name_is_served_at_its_ipv4_address(monkeypatch: pytest.MonkeyPatch) -> None:
    settings = auth_settings_from({"mode": "required", "transport": "http", "public_origin": "http://10.20.30.40:8000"})
    monkeypatch.setenv(ENV_ALLOWED_HOSTS, "10.20.30.40:*")

    assert (settings.public_origin, settings.public_host) == ("http://10.20.30.40:8000", "10.20.30.40")
    assert allowed_hosts().permits("10.20.30.40:8000")
    assert not allowed_hosts().permits("10.20.30.41:8000")


def test_with_the_site_address_of_the_https_profile_port_8000_is_published_on_the_loopback_only() -> None:
    """[E14] Compose cannot key a default on the active profile, so the bind is keyed on the variable the https
    profile needs: unset, every interface (the intranet setup); with ARCH_SITE_ADDRESS, the loopback; a stated
    ARCH_APP_BIND wins. Rendered by `docker compose config`, this gives no host address, `127.0.0.1` and the
    stated one; a port Docker publishes is not held back by a host firewall, so the bind is what closes it."""
    (published,) = _COMPOSE["services"]["app"]["ports"]

    assert published == "${ARCH_APP_BIND:-${ARCH_SITE_ADDRESS:+127.0.0.1}}:${ARCH_APP_PORT:-8000}:8000"


def test_the_example_env_states_neither_the_bind_nor_the_site_address() -> None:
    """An active line in `.env.example` would decide the bind for every posture that copies it."""
    stated = {
        line.split("=", 1)[0].strip()
        for line in (REPO_ROOT / ".env.example").read_text(encoding="utf-8").splitlines()
        if "=" in line and not line.lstrip().startswith("#")
    }

    assert {"ARCH_APP_BIND", "ARCH_SITE_ADDRESS"}.isdisjoint(stated)
