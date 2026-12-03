"""`arch-identity`, and the backend's refusal to start over a store that is behind its journal
(acceptance 1.1, 1.8a, 1.8b, 1.8c; SC04, SC05, SC06, SC25).

Old behaviour: none — there was no identity store. The refusals are tested against the restore they guard:
a store file copied back by hand used to be indistinguishable from the live one.
"""

from __future__ import annotations

import getpass
import logging
import shutil
from pathlib import Path

import pytest

from src.application.access.decision_log import RecordedDecision
from src.application.identity.accounts import create_account, disable_account
from src.application.identity.context import Identity
from src.application.identity.sessions import LoggedIn, log_in
from src.application.identity.tokens import mint_token, principal_of_token
from src.config import settings
from src.config.auth_settings import auth_settings
from src.domain.clock import epoch_seconds
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.cli import arch_identity
from src.infrastructure.identity.deployment import (
    PEPPER_GUIDE,
    PEPPER_VARIABLE,
    identity_paths,
    open_access,
    open_decision_log,
    open_identity,
)
from src.infrastructure.identity.runtime import AccessUnavailable
from tests.support.access_fixtures import serving_accounts
from tests.support.identity_fixtures import account, identity_in

_PASSWORD = "seven grey herons at dawn"
_SCOPE = TokenScope(engagements=frozenset({"ENG-A"}))


@pytest.fixture
def deployment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A workspace configured to serve accounts: settings, a pepper file, and separate store and journal paths."""
    pepper = tmp_path / "secrets" / "pepper"
    pepper.parent.mkdir()
    pepper.write_text("p" * 48 + "\n")
    password = tmp_path / "secrets" / "password"
    password.write_text(_PASSWORD + "\n")
    auth = {
        "mode": "required", "transport": "http", "public_origin": "http://arch.internal",
        "identity_store": str(tmp_path / "identity"), "revocation_journal": str(tmp_path / "journal"),
    }
    monkeypatch.setattr(settings, "load_settings", lambda: {**settings._DEFAULTS, "auth": auth})
    monkeypatch.setenv(f"{PEPPER_VARIABLE}_FILE", str(pepper))
    monkeypatch.delenv(PEPPER_VARIABLE, raising=False)
    monkeypatch.chdir(tmp_path)
    return tmp_path


def _identity(deployment: Path) -> Identity:
    return open_identity(auth_settings(), deployment)


def _run(*argv: str) -> None:
    arch_identity.main(list(argv))


def _password_file(deployment: Path) -> str:
    return str(deployment / "secrets" / "password")


class TestTheFirstOwner:
    def test_init_administrator_creates_an_owner_who_can_log_in(self, deployment: Path) -> None:
        _run("init-administrator", "--login", "owner", "--password-file", _password_file(deployment))

        logged_in = log_in(_identity(deployment), login="owner", password=_PASSWORD, now=epoch_seconds())

        assert isinstance(logged_in, LoggedIn)

    def test_it_is_refused_once_an_owner_exists(self, deployment: Path, capsys: pytest.CaptureFixture[str]) -> None:
        _run("init-administrator", "--login", "owner", "--password-file", _password_file(deployment))

        with pytest.raises(SystemExit) as refused:
            _run("init-administrator", "--login", "second", "--password-file", _password_file(deployment))

        assert "recover-administrator" in str(refused.value)

    def test_a_weak_password_is_refused(self, deployment: Path) -> None:
        weak = deployment / "secrets" / "weak"
        weak.write_text("short\n")

        with pytest.raises(SystemExit) as refused:
            _run("init-administrator", "--login", "owner", "--password-file", str(weak))

        assert "15 characters" in str(refused.value)


@pytest.mark.verifies("REQ@1796315253.hMSNJkn")
class TestRecovery:
    def test_an_owner_whose_password_is_lost_is_reset_and_every_owner_is_told(self, deployment: Path) -> None:
        identity = _identity(deployment)
        now = epoch_seconds()
        create_account(identity, login="lost", password="a password nobody remembers", system_administrator=True,
                       actor="test", now=now)
        other = create_account(
            identity, login="other", password=_PASSWORD, system_administrator=True, actor="test", now=now,
        )
        identity.store.close()  # type: ignore[attr-defined]

        _run("recover-administrator", "--login", "lost", "--password-file", _password_file(deployment))

        identity = _identity(deployment)
        assert isinstance(log_in(identity, login="lost", password=_PASSWORD, now=epoch_seconds()), LoggedIn)
        with identity.store.reading() as view:
            (notice,) = view.notices_unseen_by(other.id)
        assert notice.kind == "administrator-recovered" and getpass.getuser() in notice.detail
        entry = identity.journal.entries()[-1]
        assert entry.kind == "administrator-recovered" and entry.subject["by"] == getpass.getuser()
        assert abs(entry.at - epoch_seconds()) < 60

    def test_the_other_owner_is_told_at_their_next_login_and_only_then(self, deployment: Path) -> None:
        """SC06, end to end: a recovery made at the console reaches another owner through the backend that
        serves the same store, at that owner's next login, once."""
        identity = identity_in(deployment)
        account(identity, "lost", administrator=True, role=None)
        account(identity, "other", administrator=True, role=None)
        identity.store.close()  # type: ignore[attr-defined]

        _run("recover-administrator", "--login", "lost", "--password-file", _password_file(deployment))

        served = serving_accounts(deployment)
        first = served.log_in(served.client(), "other").json()["notices"]
        second = served.log_in(served.client(), "other").json()["notices"]

        assert [(notice["kind"], getpass.getuser() in notice["detail"]) for notice in first] == [
            ("administrator-recovered", True),
        ]
        assert second == []

    def test_recovery_creates_the_owner_where_there_is_no_such_account(self, deployment: Path) -> None:
        _run("recover-administrator", "--login", "rescue", "--password-file", _password_file(deployment))

        rescued = log_in(_identity(deployment), login="rescue", password=_PASSWORD, now=epoch_seconds())
        assert isinstance(rescued, LoggedIn)

    def test_recovery_does_not_act_on_a_store_that_is_behind_its_journal(self, deployment: Path) -> None:
        identity = _identity(deployment)
        now = epoch_seconds()
        create_account(identity, login="owner", password=_PASSWORD, system_administrator=True, actor="test", now=now)
        ada = create_account(identity, login="ada", password=_PASSWORD, actor="test", now=now)
        identity.store.close()  # type: ignore[attr-defined]
        shutil.copytree(deployment / "identity", deployment / "backup")
        identity = _identity(deployment)
        disable_account(identity, ada.id, now=now + 1)
        identity.store.close()  # type: ignore[attr-defined]
        shutil.rmtree(deployment / "identity")
        shutil.copytree(deployment / "backup", deployment / "identity")

        with pytest.raises(SystemExit) as refused:
            _run("recover-administrator", "--login", "owner", "--password-file", _password_file(deployment))

        assert "arch-identity restore" in str(refused.value)


class TestRestoreAndStartup:
    def _backed_up_then_revoked(self, deployment: Path) -> tuple[str, str]:
        """An owner with two tokens; a backup; then one token revoked and an account disabled."""
        identity = _identity(deployment)
        now = epoch_seconds()
        owner = create_account(
            identity, login="owner", password=_PASSWORD, system_administrator=True, actor="test", now=now,
        )
        ada = create_account(identity, login="ada", password=_PASSWORD, actor="test", now=now)
        kept = mint_token(identity, owner.id, name="kept", scope=_SCOPE, now=now)
        identity.store.close()  # type: ignore[attr-defined]
        shutil.copytree(deployment / "identity", deployment / "backup")
        identity = _identity(deployment)
        disable_account(identity, ada.id, now=now + 1)
        identity.store.close()  # type: ignore[attr-defined]
        shutil.rmtree(deployment / "identity")
        shutil.copytree(deployment / "backup", deployment / "identity")
        return kept.text, ada.id

    def test_a_backend_does_not_start_over_a_store_copied_back_by_hand_and_names_the_command(
        self, deployment: Path,
    ) -> None:
        self._backed_up_then_revoked(deployment)

        with pytest.raises(AccessUnavailable) as refused:
            open_access(auth_settings(), workspace=deployment, engagement="ENG-A")

        assert "arch-identity restore" in str(refused.value)
        assert "older than revocations already made" in str(refused.value)

    def test_after_the_restore_command_it_starts_and_every_earlier_credential_is_refused(
        self, deployment: Path, capsys: pytest.CaptureFixture[str],
    ) -> None:
        token, ada_id = self._backed_up_then_revoked(deployment)

        _run("restore")
        access = open_access(auth_settings(), workspace=deployment, engagement="ENG-A")

        assert "Every session and every personal access token has ended" in capsys.readouterr().out
        assert principal_of_token(access.accounts, token, source=None, now=epoch_seconds()) is None
        with access.accounts.store.reading() as view:
            assert view.account(ada_id).state == "disabled"  # type: ignore[union-attr, arg-type]

    def test_status_says_whether_the_two_are_in_step(
        self, deployment: Path, capsys: pytest.CaptureFixture[str],
    ) -> None:
        self._backed_up_then_revoked(deployment)

        _run("status")
        before = capsys.readouterr().out
        _run("restore")
        _run("status")
        after = capsys.readouterr().out

        assert "in step    : no" in before
        assert "in step    : yes" in after


class TestWhatABackendNeedsToServeAccounts:
    def test_without_a_pepper_file_it_does_not_start_and_says_how_to_make_one(
        self, deployment: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.delenv(f"{PEPPER_VARIABLE}_FILE")

        with pytest.raises(AccessUnavailable) as refused:
            open_access(auth_settings(), workspace=deployment, engagement=None)

        message = str(refused.value)
        assert "ARCH_IDENTITY_PEPPER_FILE" in message
        assert "head -c 48 /dev/urandom" in message
        assert PEPPER_GUIDE in message

    def test_a_pepper_in_the_environment_is_refused(self, deployment: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """[I-6] An environment variable is readable by `docker inspect` and by every child process."""
        monkeypatch.setenv(PEPPER_VARIABLE, "p" * 48)

        with pytest.raises(AccessUnavailable) as refused:
            open_access(auth_settings(), workspace=deployment, engagement=None)

        message = str(refused.value)
        assert "as a file" in message
        assert "ARCH_IDENTITY_PEPPER_FILE" in message
        assert PEPPER_GUIDE in message

    def test_a_short_pepper_is_refused(self, deployment: Path) -> None:
        (deployment / "secrets" / "pepper").write_text("too short\n")

        with pytest.raises(AccessUnavailable) as refused:
            open_access(auth_settings(), workspace=deployment, engagement=None)

        message = str(refused.value)
        assert "at least 32" in message
        assert "ARCH_IDENTITY_PEPPER_FILE" in message
        assert PEPPER_GUIDE in message

    def test_a_journal_kept_shorter_than_backups_is_warned_about(
        self, deployment: Path, monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture,
    ) -> None:
        """[Q-B] Retention is the deployment's to set; the product says when the two disagree."""
        auth = {**settings.load_settings()["auth"], "declared_backup_retention_days": 60,
                "revocation_journal_retention_days": 30}
        monkeypatch.setattr(settings, "load_settings", lambda: {**settings._DEFAULTS, "auth": auth})

        with caplog.at_level(logging.WARNING):
            open_access(auth_settings(), workspace=deployment, engagement=None)

        assert any("shorter than auth.declared_backup_retention_days" in record.message for record in caplog.records)

    def test_a_journal_on_the_stores_filesystem_is_warned_about(
        self, deployment: Path, caplog: pytest.LogCaptureFixture,
    ) -> None:
        with caplog.at_level(logging.WARNING):
            open_access(auth_settings(), workspace=deployment, engagement=None)

        assert any("volume of its own" in record.message for record in caplog.records)

    def test_the_guide_those_refusals_name_exists(self) -> None:
        """[D.8] A refusal that points at a page nobody can open leaves the operator where they were."""
        page, _, anchor = PEPPER_GUIDE.partition("#")
        heading = "## " + anchor.replace("-", " ").capitalize()

        assert heading in (Path(__file__).resolve().parents[2] / page).read_text(encoding="utf-8").splitlines()

    def test_a_single_user_backend_opens_no_store_and_needs_no_pepper(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: dict(settings._DEFAULTS))
        monkeypatch.delenv(f"{PEPPER_VARIABLE}_FILE", raising=False)

        access = open_access(auth_settings(), workspace=tmp_path, engagement="ENG-A")

        assert access.identity is None
        assert not (tmp_path / ".arch" / "identity").exists()

    def test_the_command_says_so_where_no_accounts_are_served(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        monkeypatch.setattr(settings, "load_settings", lambda: dict(settings._DEFAULTS))

        with pytest.raises(SystemExit, match="auth.mode"):
            _run("status")


class TestBackup:
    """[D.3a] A backup taken while the backend runs has everything committed before it started."""

    def test_the_copy_has_what_a_copy_of_the_database_file_alone_would_miss(self, deployment: Path) -> None:
        import sqlite3

        _run("init-administrator", "--login", "owner", "--password-file", _password_file(deployment))
        settings = auth_settings()
        store = identity_paths(settings, deployment)[0]
        # Held open, as a running backend holds it: the owner's row is still in the write-ahead log.
        running = open_access(settings, workspace=deployment, engagement=None)
        assert store.with_name(store.name + "-wal").stat().st_size > 0

        _run("backup", "--to", str(deployment / "backup"))

        copied = deployment / "backup" / store.name
        with sqlite3.connect(copied) as copy:
            assert copy.execute("SELECT login FROM accounts").fetchall() == [("owner",)]
            assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
        assert not copied.with_name(copied.name + "-wal").exists(), "one file is the whole copy"
        assert {path.name for path in (deployment / "backup").iterdir()} >= {
            "identity.sqlite3", "access-decisions.sqlite3", "access-policies.sqlite3",
        }
        assert running.identity is not None

    def test_writes_made_while_it_runs_do_not_tear_the_copy(self, deployment: Path) -> None:
        import sqlite3
        import threading

        from src.application.identity.accounts import create_account
        from src.infrastructure.identity.backup import back_up_databases

        _run("init-administrator", "--login", "owner", "--password-file", _password_file(deployment))
        settings = auth_settings()
        running = open_access(settings, workspace=deployment, engagement=None)
        assert running.identity is not None
        identity, stop = running.identity, threading.Event()

        def keep_writing() -> None:
            number = 0
            while not stop.is_set():
                number += 1
                create_account(
                    identity, login=f"written-{number}", password=None, actor="test", now=epoch_seconds(),
                )

        writer = threading.Thread(target=keep_writing)
        writer.start()
        try:
            written = back_up_databases(identity_paths(settings, deployment)[0].parent, deployment / "backup")
        finally:
            stop.set()
            writer.join(timeout=30)

        with sqlite3.connect(written[written.index(deployment.resolve() / "backup" / "identity.sqlite3")]) as copy:
            assert copy.execute("PRAGMA integrity_check").fetchone() == ("ok",)
            assert ("owner",) in copy.execute("SELECT login FROM accounts").fetchall()

    def test_it_refuses_a_destination_that_is_not_its_own_empty_directory(self, deployment: Path) -> None:
        _run("init-administrator", "--login", "owner", "--password-file", _password_file(deployment))
        occupied = deployment / "occupied"
        occupied.mkdir()
        (occupied / "something").write_text("x")

        with pytest.raises(SystemExit, match="not empty"):
            _run("backup", "--to", str(occupied))
        with pytest.raises(SystemExit, match="other than the identity directory"):
            _run("backup", "--to", str(identity_paths(auth_settings(), deployment)[0].parent))


_DAY = 86400


def _decided_at(at: int) -> RecordedDecision:
    return RecordedDecision(
        at=at, principal_id="acc_x", token_id=None, operation_id="entities_list_entities", action="read",
        resource='Repository::"ENG-A"', outcome="allow", reason=None, determining=(),
    )


def _aged(deployment: Path) -> tuple[str, int]:
    """A deployment holding a long-disabled account and two decisions either side of the 180-day default."""
    now = epoch_seconds()
    identity = _identity(deployment)
    gone = create_account(identity, login="gone", password=_PASSWORD, actor="test", now=now - 100 * _DAY)
    disable_account(identity, gone.id, now=now - 91 * _DAY)
    log = open_decision_log(auth_settings(), deployment)
    log.record(_decided_at(now - 181 * _DAY))
    log.record(_decided_at(now - _DAY))
    log.close()
    return gone.id, now


def _kept(deployment: Path, now: int) -> list[int]:
    log = open_decision_log(auth_settings(), deployment)
    try:
        return [now - entry.at for entry in log.decisions().items if entry.principal_id == "acc_x"]
    finally:
        log.close()


class TestRetentionIsApplied:
    """[SC25] What the retention settings say is removed, by the command and at every start."""

    def test_the_purge_command_removes_what_the_retention_periods_have_passed(self, deployment: Path) -> None:
        gone, now = _aged(deployment)

        _run("purge")

        with _identity(deployment).store.reading() as view:
            purged = view.account(gone)
        assert purged is not None and (purged.state, purged.login) == ("purged", None)
        assert _kept(deployment, now) == [_DAY]

    def test_a_start_removes_it_too(self, deployment: Path) -> None:
        gone, now = _aged(deployment)

        open_access(auth_settings(), workspace=deployment, engagement=None)

        with _identity(deployment).store.reading() as view:
            purged = view.account(gone)
        assert purged is not None and purged.state == "purged"
        assert _kept(deployment, now) == [_DAY]
