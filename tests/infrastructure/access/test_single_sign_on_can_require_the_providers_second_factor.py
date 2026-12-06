"""A deployment can refuse a login through the provider that did not use the sign-in method it requires. [B169]

Before, any valid ID token logged in, whether the person had used a second factor at the provider or not, and the
deployment could not ask for one (ASVS 6.8.4, 10.3.4). `auth.oidc_required_acr` and `auth.oidc_required_amr` state
what the token must show.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest

from src.infrastructure.identity.oidc_client import unmet_sign_in_method
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_provider import TestProvider

_LOGIN = "/api/access/sso/login"
_STRONG = "urn:example:loa:mfa"


def _sign_in(tmp_path: Path, stated: dict[str, object], **claims: object) -> tuple[bool, str]:
    """Whether a round trip through the provider, answering with `claims`, ends signed in; and what was asked."""
    provider = TestProvider()
    browser = serving_accounts(tmp_path, provider=provider, **stated).client()
    page = browser.get(_LOGIN).text
    location = page.split('url=', 1)[1].split('"', 1)[0].replace("&amp;", "&")
    browser.get(provider.authorize(location, **claims))
    me: dict[str, Any] = browser.get("/api/access/me").json()
    return bool(me["authenticated"]), location


def test_a_token_without_the_required_method_is_refused(tmp_path: Path) -> None:
    signed_in, _ = _sign_in(tmp_path, {"oidc_required_amr": ["mfa"]}, amr=["pwd"])

    assert not signed_in


def test_a_token_with_one_of_the_required_methods_signs_in(tmp_path: Path) -> None:
    signed_in, _ = _sign_in(tmp_path, {"oidc_required_amr": ["mfa", "hwk"]}, amr=["pwd", "hwk"])

    assert signed_in


def test_a_required_context_class_is_asked_for_and_checked(tmp_path: Path) -> None:
    signed_in, asked = _sign_in(tmp_path / "strong", {"oidc_required_acr": [_STRONG]}, acr=_STRONG)
    weak, _ = _sign_in(tmp_path / "weak", {"oidc_required_acr": [_STRONG]}, acr="urn:example:loa:pwd")

    assert signed_in and not weak
    assert parse_qs(urlsplit(asked).query)["acr_values"] == [_STRONG]


def test_without_the_settings_any_valid_token_signs_in(tmp_path: Path) -> None:
    signed_in, asked = _sign_in(tmp_path, {})

    assert signed_in and "acr_values" not in parse_qs(urlsplit(asked).query)


@pytest.mark.parametrize(("claims", "named"), [({}, "auth.oidc_required_amr"), ({"amr": "mfa"}, None)])
def test_the_refusal_names_the_setting_and_a_lone_method_counts(claims: dict[str, object], named: str | None) -> None:
    unmet = unmet_sign_in_method(claims, acr=frozenset(), amr=frozenset({"mfa"}))

    assert (unmet is None) if named is None else (unmet is not None and named in unmet)
