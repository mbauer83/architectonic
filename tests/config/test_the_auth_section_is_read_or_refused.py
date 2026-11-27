"""The `auth:` settings section: defaults that keep a local installation as it is, and refusals.

A value the reader cannot act on is refused, never defaulted: `mode: requierd` falling back to `none`
would start a backend with no authentication on a deployment whose operator asked for it.
"""

from __future__ import annotations

import pytest

from src.config import auth_settings as module
from src.config import settings
from src.config.auth_settings import AuthSettingsInvalid, auth_settings


@pytest.fixture
def configure(monkeypatch: pytest.MonkeyPatch):
    def apply(**auth: object) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: {"auth": auth})

    return apply


def test_an_installation_that_says_nothing_runs_without_accounts(configure) -> None:
    configure()

    read = auth_settings()

    assert read.mode == "none"
    assert not read.required
    assert (read.session_idle_seconds, read.session_absolute_seconds) == (30 * 60, 12 * 3600)
    assert (read.token_default_days, read.token_max_days) == (30, 90)
    assert read.deactivated_retention_days == 90


def test_a_settings_document_without_the_section_reads_the_same(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "load_settings", lambda: {})

    assert auth_settings().mode == "none"


@pytest.mark.parametrize("mode", ["requierd", "", None, True, "REQUIRED"])
def test_a_mode_it_does_not_know_is_refused_not_defaulted(configure, mode: object) -> None:
    configure(mode=mode)

    with pytest.raises(AuthSettingsInvalid, match="auth.mode"):
        auth_settings()


def test_required_needs_the_public_origin(configure) -> None:
    configure(mode="required")

    with pytest.raises(AuthSettingsInvalid, match="auth.public_origin"):
        auth_settings()


def test_the_origin_is_held_to_the_stated_transport(configure) -> None:
    configure(mode="required", transport="http", public_origin="https://arch.internal")

    with pytest.raises(AuthSettingsInvalid, match="transport"):
        auth_settings()


@pytest.mark.parametrize("origin", ["arch.internal", "http://arch.internal/app", "ftp://arch.internal", "http://"])
def test_an_origin_that_is_not_scheme_host_port_is_refused(configure, origin: str) -> None:
    configure(mode="required", transport="http", public_origin=origin)

    with pytest.raises(AuthSettingsInvalid, match="public_origin"):
        auth_settings()


def test_the_origin_is_normalised(configure) -> None:
    configure(mode="required", transport="http", public_origin="http://Arch.Internal:8000/")

    assert auth_settings().public_origin == "http://arch.internal:8000"


def test_the_ceilings_hold_whatever_the_setting_says(configure) -> None:
    configure(login_failure_limit=5000, token_max_days=400, token_default_days=200)

    read = auth_settings()

    assert read.login_failure_limit == module.LOGIN_FAILURE_CEILING
    assert read.token_max_days == module.TOKEN_LIFETIME_CEILING_DAYS
    assert read.token_default_days == module.TOKEN_LIFETIME_CEILING_DAYS


@pytest.mark.parametrize("key", ["session_idle_minutes", "session_absolute_hours", "login_failure_limit"])
@pytest.mark.parametrize("value", [0, -1, "30", 1.5, True])
def test_a_duration_or_count_must_be_a_positive_whole_number(configure, key: str, value: object) -> None:
    configure(**{key: value})

    with pytest.raises(AuthSettingsInvalid, match=key):
        auth_settings()


def test_the_journal_is_kept_as_long_as_backups_unless_stated(configure) -> None:
    """[Q-B] Retention is the deployment's: the default follows the declared backup retention."""
    configure(declared_backup_retention_days=60)
    assert auth_settings().journal_retention_days == 60
    assert not auth_settings().journal_retention_is_shorter_than_backups

    configure(declared_backup_retention_days=60, revocation_journal_retention_days=30)
    assert auth_settings().journal_retention_days == 30
    assert auth_settings().journal_retention_is_shorter_than_backups


_SERVED = {"mode": "required", "transport": "https", "public_origin": "https://arch.example.org"}
_PROVIDER = {"oidc_issuer": "https://login.example.org/realms/main/", "oidc_client_id": "architectonic"}


class TestSingleSignOn:
    def test_nothing_stated_means_no_single_sign_on_and_passwords_for_everyone(self, configure) -> None:
        configure(**_SERVED)

        read = auth_settings()

        assert not read.single_sign_on
        assert read.password_login == "everyone"

    def test_an_issuer_and_a_client_id_turn_it_on(self, configure) -> None:
        configure(**_SERVED, **_PROVIDER, oidc_group_mapping={"architects": "modellers"})

        read = auth_settings()

        assert read.single_sign_on
        assert read.oidc_issuer == "https://login.example.org/realms/main"
        assert read.oidc_group_mapping == (("architects", "modellers"),)
        assert read.oidc_groups_claim == "groups"

    @pytest.mark.parametrize("half", [{"oidc_issuer": "https://login.example.org"}, {"oidc_client_id": "x"}])
    def test_half_a_provider_is_refused_not_read_as_none(self, configure, half: dict[str, object]) -> None:
        configure(**_SERVED, **half)

        with pytest.raises(AuthSettingsInvalid, match="together"):
            auth_settings()

    @pytest.mark.parametrize("issuer", ["login.example.org", "ftp://login.example.org", "https://x/?a=b"])
    def test_an_issuer_that_is_not_a_url_is_refused(self, configure, issuer: str) -> None:
        configure(**_SERVED, oidc_issuer=issuer, oidc_client_id="architectonic")

        with pytest.raises(AuthSettingsInvalid, match="oidc_issuer"):
            auth_settings()

    def test_the_leeway_never_exceeds_two_minutes(self, configure) -> None:
        """[8.1] A wider window would accept an ID token long after it ended."""
        configure(**_SERVED, **_PROVIDER, oidc_leeway_seconds=600)

        assert auth_settings().oidc_leeway_seconds == 120

    def test_break_glass_needs_a_provider_and_someone_named(self, configure) -> None:
        configure(**_SERVED, password_login="break_glass", break_glass_logins=["owner"])
        with pytest.raises(AuthSettingsInvalid, match="break_glass"):
            auth_settings()

        configure(**_SERVED, **_PROVIDER, password_login="break_glass")
        with pytest.raises(AuthSettingsInvalid, match="break_glass"):
            auth_settings()

        configure(**_SERVED, **_PROVIDER, password_login="break_glass", break_glass_logins=["owner"])
        assert auth_settings().break_glass_logins == ("owner",)

    def test_a_mapping_that_is_not_text_to_text_is_refused(self, configure) -> None:
        configure(**_SERVED, **_PROVIDER, oidc_group_mapping={"architects": ["a", "b"]})

        with pytest.raises(AuthSettingsInvalid, match="oidc_group_mapping"):
            auth_settings()
