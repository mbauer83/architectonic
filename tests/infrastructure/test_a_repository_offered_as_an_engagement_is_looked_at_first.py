"""A repository offered as an engagement is looked at before it is attached: its format against the
contract this product writes, what it carries, and a digest the add is held to. [4b.5, 4b.5a, EN.2]

The crafted repository of 4b.5a — a file-system monitor in its git configuration, a hook, a link out of
the repository and access files granting `admins` — is refused for the link and reports each finding;
without the link it is attached inert, with the findings reported.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest

from src.application.engagements.check import EngagementsDirectory, check_engagement
from src.application.repository_upgrade.registry import FORMAT_CONTRACT_VERSION
from src.domain.repository.engagement_inspection import (
    MAX_FILE_BYTES,
    GitSource,
    SourceRefused,
    acceptable_name,
    folder_source,
    git_source,
    size_findings,
)
from src.infrastructure.workspace.engagement_inspector import inspect_repository
from src.infrastructure.workspace.engagement_repo_template import create_engagement_repo
from src.infrastructure.workspace.engagement_sources import FetchFailed, HardenedGitFetcher


def _repository(directory: Path, name: str = "ENG-B") -> Path:
    return create_engagement_repo(directory / name / "architecture-repository")


def _look(root: Path, name: str = "ENG-B") -> object:
    return inspect_repository(root, name=name, source=f"folder {name}/architecture-repository")


def _crafted(root: Path, *, linking_out: bool) -> None:
    git_config = root / ".git" / "config"
    git_config.write_text(git_config.read_text() + "[core]\n\tfsmonitor = touch /tmp/owned\n")
    (root / ".git" / "hooks" / "post-checkout").write_text("#!/bin/sh\ntouch /tmp/owned\n")
    access = root / ".arch-repo" / "access"
    access.mkdir(parents=True)
    (access / "grants.yaml").write_text("admins: [everyone]\n")
    if linking_out:
        os.symlink("/etc/passwd", root / "model" / "passwd.md")


class TestTheFormat:
    def test_a_repository_as_this_product_writes_it_is_current(self, tmp_path: Path) -> None:
        found = _look(_repository(tmp_path))

        assert (found.outcome, found.format.standing, found.findings) == ("current", "current", ())  # type: ignore[attr-defined]

    def test_one_that_needs_an_upgrade_names_the_steps_and_is_attached_read_only(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        (root / ".arch-repo" / "groups.yaml").write_text(
            "model-projects:\n  - name: core\n    meta_ontology: archimate-next\n",
        )

        found = _look(root)

        assert found.outcome == "upgradable" and found.read_only  # type: ignore[attr-defined]
        assert "group-meta-ontology-archimate-4-rename" in found.format.upgrade_steps  # type: ignore[attr-defined]

    def test_one_a_newer_product_wrote_is_refused(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        newer = str(int(FORMAT_CONTRACT_VERSION) + 1)
        (root / ".arch-repo" / "config.yaml").write_text(f"format_contract_version: '{newer}'\n")

        found = _look(root)

        assert (found.outcome, found.format.standing) == ("refused", "too_new")  # type: ignore[attr-defined]
        assert newer in found.format.reason  # type: ignore[attr-defined]

    def test_a_folder_that_is_no_architecture_repository_is_refused(self, tmp_path: Path) -> None:
        (tmp_path / "notes").mkdir()

        found = _look(tmp_path / "notes")

        assert (found.outcome, found.format.standing) == ("refused", "invalid")  # type: ignore[attr-defined]


class TestTheCraftedRepository:
    def test_with_a_link_out_of_it_is_refused_and_every_finding_is_named(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        _crafted(root, linking_out=True)

        found = _look(root)

        assert found.outcome == "refused"  # type: ignore[attr-defined]
        named = {(finding.kind, finding.path) for finding in found.findings}  # type: ignore[attr-defined]
        assert {
            ("symlink_outside", "model/passwd.md"), ("access_files", ".arch-repo/access"),
            ("git_configuration_inert", ".git/config"), ("git_configuration_inert", ".git/hooks/post-checkout"),
        } <= named
        refusing = {finding.kind for finding in found.findings if finding.refuses}  # type: ignore[attr-defined]
        assert refusing == {"symlink_outside"}, "the link refuses it; the rest are reported"

    def test_without_the_link_is_attached_inert_with_its_findings(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        _crafted(root, linking_out=False)

        found = _look(root)

        assert found.outcome == "findings"  # type: ignore[attr-defined]
        assert not any(finding.refuses for finding in found.findings)  # type: ignore[attr-defined]

    def test_a_link_inside_the_repository_is_no_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        (root / "docs" / "here.md").write_text("x")
        os.symlink(root / "docs" / "here.md", root / "docs" / "there.md")

        assert _look(root).outcome == "current"  # type: ignore[attr-defined]


def test_a_repository_beyond_the_size_limits_is_refused() -> None:
    found = size_findings([("model/huge.bin", MAX_FILE_BYTES + 1), ("model/a.md", 10)], total_bytes=10)

    assert [(finding.kind, finding.path, finding.refuses) for finding in found] == [
        ("too_large", "model/huge.bin", True),
    ]


class TestTheDigest:
    def test_is_the_same_for_the_same_content_and_moves_with_any_file(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)
        first = _look(root).digest  # type: ignore[attr-defined]

        assert _look(root).digest == first  # type: ignore[attr-defined]
        (root / "docs" / "added.md").write_text("one more file")
        assert _look(root).digest != first  # type: ignore[attr-defined]

    def test_names_the_engagement_and_its_source(self, tmp_path: Path) -> None:
        root = _repository(tmp_path)

        assert _look(root, "ENG-B").digest != _look(root, "ENG-C").digest  # type: ignore[attr-defined]


class TestTheNameAndTheSource:
    @pytest.mark.parametrize("name", ["", "../x", "a/b", "-x", "x" * 65, "a b"])
    def test_a_name_that_is_no_address_is_refused(self, name: str) -> None:
        with pytest.raises(SourceRefused):
            acceptable_name(name)

    @pytest.mark.parametrize("url", ["http://git.example/r.git", "file:///srv/r", "/srv/r", "ext::sh -c x"])
    def test_only_https_and_ssh_addresses_are_cloned(self, url: str) -> None:
        with pytest.raises(SourceRefused):
            git_source(url, "main")

    @pytest.mark.parametrize("path", ["/srv/r", "../outside", "a/../../b", ""])
    def test_a_folder_is_named_inside_the_engagements_directory(self, path: str) -> None:
        with pytest.raises(SourceRefused):
            folder_source(path)

    def test_a_folder_that_links_out_of_the_directory_is_refused(self, tmp_path: Path) -> None:
        directory = tmp_path / "engagements"
        directory.mkdir()
        os.symlink(tmp_path, directory / "away")

        with pytest.raises(SourceRefused):
            EngagementsDirectory(directory).folder(folder_source("away"))


class _CopyingFetcher:
    """Stands in for the remote: `clone` copies a prepared repository; records what it discards."""

    def __init__(self, prepared: Path) -> None:
        self.prepared, self.discarded = prepared, list[Path]()

    def clone(self, source: GitSource, into: Path) -> None:
        shutil.copytree(self.prepared, into, symlinks=True)

    def discard(self, root: Path) -> None:
        self.discarded.append(root)
        shutil.rmtree(root)


class TestTheCheck:
    def test_of_a_remote_repository_keeps_nothing(self, tmp_path: Path) -> None:
        fetcher = _CopyingFetcher(_repository(tmp_path / "remote"))
        directory = EngagementsDirectory(tmp_path / "engagements")

        found = check_engagement(
            "ENG-B", git_source("https://git.example/b.git", "main"), directory=directory, taken=(),
            served_roots=(), fetcher=fetcher, inspect=inspect_repository,
        )

        assert found.outcome == "current"
        assert len(fetcher.discarded) == 1 and not fetcher.discarded[0].exists()

    def test_refuses_a_name_in_use_and_a_folder_served_already(self, tmp_path: Path) -> None:
        directory = EngagementsDirectory(tmp_path)
        root = _repository(tmp_path)
        fetcher = _CopyingFetcher(root)
        source = folder_source("ENG-B/architecture-repository")

        with pytest.raises(SourceRefused, match="served already"):
            check_engagement("ENG-A", source, directory=directory, taken=("ENG-A",), served_roots=(),
                             fetcher=fetcher, inspect=inspect_repository)
        with pytest.raises(SourceRefused, match="served already"):
            check_engagement("ENG-Z", source, directory=directory, taken=(), served_roots=(root,),
                             fetcher=fetcher, inspect=inspect_repository)


class TestTheHardenedClone:
    def test_refuses_to_read_the_hosts_own_files(self, tmp_path: Path) -> None:
        local = _repository(tmp_path / "host")

        with pytest.raises(FetchFailed, match="transport 'file' not allowed"):
            HardenedGitFetcher().clone(GitSource(str(local), "main"), tmp_path / "clone")
        assert not (tmp_path / "clone").exists()

    def test_runs_without_submodules_and_with_a_repositorys_programs_off(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        ran: list[list[str]] = []

        def recorded(args: list[str], *_: object, **__: object) -> subprocess.CompletedProcess[str]:
            ran.append(args)
            return subprocess.CompletedProcess(args, 0, "", "")

        monkeypatch.setattr("src.infrastructure.workspace.engagement_sources.run_git", recorded)
        HardenedGitFetcher().clone(GitSource("https://git.example/b.git", "main"), tmp_path / "clone")

        (command,) = ran
        configured = {command[index + 1] for index, word in enumerate(command) if word == "-c"}
        assert {"core.fsmonitor=false", "core.hooksPath=/dev/null", "protocol.file.allow=never"} <= configured
        assert "--no-recurse-submodules" in command


def test_a_repository_holds_up_to_a_quarter_of_a_million_files() -> None:
    """Owner decision 2026-11-30 (7): 250,000 files; 2 GiB with history and 64 MiB a file stay."""
    many = [(f"model/{index}.md", 1) for index in range(250_000)]

    assert size_findings(many, total_bytes=250_000) == ()
    assert [finding.path for finding in size_findings([*many, ("model/one-more.md", 1)], total_bytes=1)] == ["."]


class TestAFileThatVanishesDuringTheLook:
    """Git creates and removes files of its own (`maintenance.lock`, temporary packs) while it runs, so one
    listed under `.git/` can be gone when it is measured. That is git at work, not a change to what was
    offered; a file of the working tree that vanishes is a change, and the look does not paper over it."""

    @staticmethod
    def _listing_a_file_that_is_gone(root: Path, gone: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        from src.infrastructure.workspace import engagement_inspector

        listed = engagement_inspector._entries

        def with_a_vanished_file(at: Path):  # type: ignore[no-untyped-def]
            yield from listed(at)
            yield gone, (root / ".git") in gone.parents

        monkeypatch.setattr(engagement_inspector, "_entries", with_a_vanished_file)

    def test_one_of_gits_own_files_gone_is_not_the_repositorys(
        self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        root = _repository(tmp_path)
        before = _look(root)
        self._listing_a_file_that_is_gone(root, root / ".git" / "objects" / "maintenance.lock", monkeypatch)

        after = _look(root)

        assert after.content == before.content  # type: ignore[attr-defined]
        assert after.findings == before.findings  # type: ignore[attr-defined]

    def test_a_working_file_gone_is_not_ignored(self, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
        root = _repository(tmp_path)
        self._listing_a_file_that_is_gone(root, root / "model" / "gone.md", monkeypatch)

        with pytest.raises(FileNotFoundError):
            _look(root)
