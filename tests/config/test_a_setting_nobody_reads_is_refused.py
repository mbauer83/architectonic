"""A key in the settings document that is not a setting is refused at start, by name.

It was ignored, and the default stayed in force without a word. `session_idle_seconds` for
`session_idle_minutes` left a session good for thirty idle minutes whatever its author meant; `auht:` for
`auth:` left a deployment serving without accounts. The document reads as its author intended, so nothing
shows them the mistake — except being told, with the setting it most resembles.

Asked of every section through the one reader of the document, and of the two that are read by a reader
of their own.
"""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from src.config import settings
from src.config.auth_settings import AuthSettingsInvalid, auth_settings, auth_settings_from
from src.config.mail_settings import MailSettingsInvalid, mail_settings_from
from src.config.unknown_settings import (
    SettingsInvalid,
    refuse_what_nothing_reads,
    tolerating_what_nothing_reads,
)

_SERVED = {"mode": "required", "transport": "http", "public_origin": "http://arch.example"}


def _document(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stated: dict[str, object]) -> None:
    path = tmp_path / "settings.yaml"
    path.write_text(yaml.safe_dump(stated), encoding="utf-8")
    monkeypatch.setenv("ARCH_SETTINGS_PATH", str(path))


class TestTheAuthSection:
    def test_a_misspelt_period_is_refused_and_the_setting_it_resembles_is_named(self) -> None:
        with pytest.raises(AuthSettingsInvalid) as refused:
            auth_settings_from({**_SERVED, "session_idle_seconds": 900})

        assert "'auth.session_idle_seconds'" in str(refused.value)
        assert "'auth.session_idle_minutes'" in str(refused.value)

    def test_it_is_refused_when_read_from_the_document_too(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        _document(tmp_path, monkeypatch, {"auth": {**_SERVED, "client_network": ["10.0.0.0/8"]}})

        with pytest.raises(AuthSettingsInvalid, match="auth.client_networks"):
            auth_settings()

    def test_every_setting_it_has_is_still_taken(self) -> None:
        taken = auth_settings_from({**_SERVED, "session_idle_minutes": 15, "client_networks": ["10.0.0.0/8"]})

        assert taken.session_idle_seconds == 900 and taken.client_networks == ("10.0.0.0/8",)


class TestTheMailSection:
    def test_names_the_setting_a_misspelt_one_resembles(self) -> None:
        with pytest.raises(MailSettingsInvalid) as refused:
            mail_settings_from({"host": "mail.example", "from": "arch@example.org", "securty": "starttls"})

        assert "'mail.securty'" in str(refused.value) and "'mail.security'" in str(refused.value)


class TestTheDocument:
    def test_a_misspelt_section_is_refused(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """The whole section would be ignored — here the one that says accounts are required."""
        _document(tmp_path, monkeypatch, {"auht": _SERVED})

        with pytest.raises(SettingsInvalid) as refused:
            settings.load_settings()

        assert "'auht'" in str(refused.value) and "'auth'" in str(refused.value)

    @pytest.mark.parametrize(
        ("stated", "named", "resembles"),
        [
            ({"backend": {"allow_remote_without_auht": True}}, "backend.allow_remote_without_auht",
             "backend.allow_remote_without_auth"),
            ({"backend": {"prot": 9000}}, "backend.prot", "backend.port"),
            ({"diagrams": {"render_dip": 300}}, "diagrams.render_dip", "diagrams.render_dpi"),
            ({"validation": {"viewpoint_enforcment": "block"}}, "validation.viewpoint_enforcment",
             "validation.viewpoint_enforcement"),
            ({"viewpoints": {"execution_max_entity": 10}}, "viewpoints.execution_max_entity",
             "viewpoints.execution_max_entities"),
            ({"assurance": {"neighbours_max_hops": 2}}, "assurance.neighbours_max_hops",
             "assurance.neighbors_max_hops"),
            ({"exchange": {"max_document_byte": 1}}, "exchange.max_document_byte", "exchange.max_document_bytes"),
            ({"update": {"repo": "a/b"}}, "update.repo", ""),
            ({"guidance": {"default_sources": "x"}}, "guidance.default_sources", "guidance.default_source"),
            ({"storage": {"assurance": {"max_clasification": "TLP:RED"}}}, "storage.assurance.max_clasification",
             "storage.assurance.max_classification"),
            ({"storage": {"read_model": {"semantic_serach": True}}}, "storage.read_model.semantic_serach",
             "storage.read_model.semantic_search"),
            ({"storage": {"asurance": {}}}, "storage.asurance", "storage.assurance"),
            ({"repo_init": {"default_brach": "trunk"}}, "repo_init.default_brach", "repo_init.default_branch"),
            ({"deployment": {"workspace_rot": "/srv/arch"}}, "deployment.workspace_rot", "deployment.workspace_root"),
            ({"repo_init": {"engagement": {"default_brach": "trunk"}}}, "repo_init.engagement.default_brach",
             "repo_init.engagement.default_branch"),
        ],
    )
    def test_a_misspelt_setting_is_refused_in_every_section(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch, stated: dict[str, object], named: str,
        resembles: str,
    ) -> None:
        _document(tmp_path, monkeypatch, stated)

        with pytest.raises(SettingsInvalid) as refused:
            settings.load_settings()

        assert f"'{named}'" in str(refused.value)
        assert not resembles or f"'{resembles}'" in str(refused.value)

    def test_a_document_of_real_settings_is_read(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        """Every setting there is a default for, stated, and a module's own section, which is not held
        to a list here."""
        everything: dict[str, object] = {
            name: dict(defaults) for name, defaults in settings._DEFAULTS.items()  # noqa: SLF001
        }
        everything["repo_init"] = {"default_branch": "trunk", "engagement": {"default_branch": "work"},
                                   "enterprise": {"commit_author_name": "Bot"}}
        everything["modules"] = {"assurance": {"enabled": False, "anything": 1}}
        everything["deployment"] = {"guidance_cache_root": "/srv/arch/guidance-cache", "archive": {"s3_bucket": "b"}}
        everything["auth"] = dict(_SERVED)
        everything["mail"] = {"host": "mail.example", "from": "arch@example.org"}
        _document(tmp_path, monkeypatch, everything)

        read = settings.load_settings()

        assert read["repo_init"]["default_branch"] == "trunk" and read["backend"]["port"] == 8000
        assert settings.repo_init_default_branch("engagement") == "work"

    def test_the_documents_this_product_ships_are_read(self, monkeypatch: pytest.MonkeyPatch) -> None:
        shipped = Path(settings.__file__).resolve().parents[2] / "config"
        for document in sorted(shipped.glob("settings*.yaml")):
            monkeypatch.setenv("ARCH_SETTINGS_PATH", str(document))
            settings.load_settings()
            auth_settings_from(settings.load_settings()["auth"] or {})


_SECTIONS = {*settings._DEFAULTS, "auth", "mail", "modules", "deployment"}  # noqa: SLF001
_REPOSITORY = Path(settings.__file__).resolve().parents[2]


def _settings_examples() -> list[tuple[str, dict[str, object]]]:
    """Every YAML example in the documentation that is a settings document: its sections are settings
    sections, all of them or all but a misspelt few."""
    found = []
    for page in sorted((_REPOSITORY / "docs").rglob("*.md")):
        for number, block in enumerate(re.findall(r"```yaml\n(.*?)```", page.read_text(encoding="utf-8"), re.S)):
            try:
                stated = yaml.safe_load(block)
            except yaml.YAMLError:
                continue
            if isinstance(stated, dict) and len(set(stated) & _SECTIONS) * 2 > len(stated):
                found.append((f"{page.relative_to(_REPOSITORY)}#{number}", stated))
    return found


def test_every_settings_example_in_the_documentation_is_read() -> None:
    """A section another reader takes from the same document was found this way: the reference documents
    `deployment:`, which the deployment layout reads and this check did not know."""
    examples = _settings_examples()
    assert len(examples) >= 3, "the reference and the access pages show settings"

    for where, stated in examples:
        try:
            refuse_what_nothing_reads(stated, settings._DEFAULTS)  # noqa: SLF001
        except SettingsInvalid as refused:
            pytest.fail(f"{where}: {refused}")
        for section, read in (("auth", auth_settings_from), ("mail", mail_settings_from)):
            if isinstance(stated.get(section), dict):
                try:
                    read(stated[section])  # type: ignore[operator]
                except (AuthSettingsInvalid, MailSettingsInvalid) as refused:
                    assert "does not read" not in str(refused), f"{where}: {refused}"


def test_the_backend_says_so_at_start_and_does_not_start(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str],
) -> None:
    from src.infrastructure.backend import arch_backend  # noqa: PLC0415

    _document(tmp_path, monkeypatch, {"backend": {"allow_remote_without_auht": True}})

    with pytest.raises(SystemExit) as stopped:
        arch_backend.main(["--host", "0.0.0.0", "--port", "1"])  # noqa: S104 - never bound: refused first

    assert stopped.value.code == 2
    said = capsys.readouterr().err
    assert "backend.allow_remote_without_auht" in said and "backend.allow_remote_without_auth" in said
    assert "Traceback" not in said


@pytest.mark.parametrize("command", ["--status", "--stop"])
def test_a_running_backend_is_looked_at_and_stopped_whatever_the_document_says(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str], command: str,
) -> None:
    """Someone misspells a setting while the backend runs. They must still be able to see it and stop
    it: both commands say what is wrong with the document and go on with the defaults for what they
    read. The bad key is passed over for them, as every key that is not one used to be."""
    from src.infrastructure.backend import arch_backend, backend_control  # noqa: PLC0415

    _document(tmp_path, monkeypatch, {"backend": {"prot": 9000, "min_log_level": "WARNING"}, "auht": _SERVED})
    asked: list[str] = []
    monkeypatch.setattr(
        backend_control, "backend_status",
        lambda port=None: asked.append("status") or {"running": True, "reason": "ok", "pid": 321, "port": 8000},
    )
    monkeypatch.setattr(
        backend_control, "stop_backend",
        lambda port=None: asked.append("stop") or {"stopped": False, "reason": "not_running", "port": 8000},
    )

    arch_backend.main([command])

    said = capsys.readouterr()
    assert asked == [command.removeprefix("--")], "the command was carried out"
    assert "'backend.prot'" in said.err and "'auht'" in said.err, "and said what is wrong, on the error stream"
    assert "Traceback" not in said.err
    with pytest.raises(SettingsInvalid):
        settings.load_settings()  # passed over for that command only


def test_what_is_passed_over_for_those_commands_is_refused_again_after(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    _document(tmp_path, monkeypatch, {"backend": {"prot": 9000, "port": 9100}})

    with tolerating_what_nothing_reads():
        assert settings.load_settings()["backend"]["port"] == 9100, "what is a setting is still read"
        assert auth_settings_from({**_SERVED, "session_idle_seconds": 1}).session_idle_seconds == 1800
    with pytest.raises(SettingsInvalid):
        settings.load_settings()
