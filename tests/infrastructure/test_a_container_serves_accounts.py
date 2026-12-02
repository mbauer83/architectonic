"""The compose deployment serves accounts, configured from `.env` (acceptance D.4, D.6; row 9.3).

Old behaviour: `docker-compose.yml` ran the backend without sign-in and opted in to a remote bind with
`--allow-remote-without-auth`, leaving the network as the only access boundary. It now serves accounts:
`ARCH_AUTH_MODE` defaults to `required`, and the entrypoint's settings step writes the mode, the transport,
the public origin and the address settings from `.env` into the live settings document — each only when
stated, so a mounted settings document that says it all is left alone.
"""

from __future__ import annotations

from pathlib import Path

import yaml  # type: ignore[import-untyped]

from src.config.auth_settings import auth_settings_from
from tests.support.container_settings_step import run_settings_step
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
