"""`arch-repair upgrade --commit` writes the tiers a deployment owns, and records what it wrote (B81).

A container upgraded its cloned enterprise mirror in place and left the migration in the working tree,
so the next start's `arch-init` refused the dirty clone: the container could not start a second time.
The enterprise tier is maintained upstream; the deployment only pulls it, and a backend reads the older
format correctly. So the upgrade evaluates and reports that tier and leaves it alone unless the
deployment owns it (`--admin-mode`, as for the backend). What it does write is committed as one
recognisable commit where that is unambiguous — the repository is its own and was clean.
"""

from __future__ import annotations

import json
import os
import subprocess
import time
from pathlib import Path

import pytest

from src.infrastructure.cli import _upgrade_tiers as tiers
from src.infrastructure.cli import arch_repair_upgrade as cli
from src.infrastructure.git import index_lock as locks
from tests.cli.test_arch_repair_upgrade_deployment import _init_repo, _repo_registry


@pytest.fixture(autouse=True)
def _no_real_backend(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(cli, "probe_backend_url", lambda *_a, **_k: False)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def _clean(repo: Path) -> bool:
    return _git(repo, "status", "--porcelain") == ""


def _lagging_deployment(tmp_path: Path) -> tuple[Path, Path]:
    """An engagement clone and an enterprise mirror, both at the old format and both clean."""
    engagement, enterprise = tmp_path / "engagement", tmp_path / "enterprise"
    _init_repo(engagement)
    _init_repo(enterprise)
    return engagement, enterprise


def _upgrade(*args: str) -> int:
    return cli.main_upgrade([*args, "--commit"], registry=_repo_registry())


def test_a_second_start_over_a_lagging_enterprise_remote_finds_both_tiers_clean(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, enterprise = _lagging_deployment(tmp_path)
    enterprise_head = _git(enterprise, "rev-parse", "HEAD")

    assert _upgrade("--repo-root", str(engagement), "--enterprise-root", str(enterprise)) == 0

    assert (engagement / "current.txt").exists(), "the engagement was not upgraded"
    assert _clean(engagement), "the engagement's migration was left in the working tree"
    assert _git(engagement, "log", "-1", "--format=%s").startswith("Upgrade the persisted repository format")
    assert not (enterprise / "current.txt").exists(), "the enterprise mirror was written"
    assert _clean(enterprise) and _git(enterprise, "rev-parse", "HEAD") == enterprise_head
    assert "does not own the enterprise tier" in capsys.readouterr().err

    # The restart: everything `arch-init` checks is clean, and the upgrade is a no-op.
    assert _upgrade("--repo-root", str(engagement), "--enterprise-root", str(enterprise)) == 0
    assert _clean(engagement) and _clean(enterprise)


def test_admin_mode_owns_the_enterprise_tier_and_upgrades_it(tmp_path: Path) -> None:
    engagement, enterprise = _lagging_deployment(tmp_path)

    assert _upgrade("--repo-root", str(engagement), "--enterprise-root", str(enterprise), "--admin-mode") == 0

    assert (enterprise / "current.txt").exists()
    assert _clean(enterprise)


def test_a_workspace_enterprise_root_is_an_enterprise_tier(tmp_path: Path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    engagement, enterprise = _lagging_deployment(tmp_path)
    monkeypatch.setattr(
        tiers, "load_init_state",
        lambda _ws: {"engagement_root": str(engagement), "enterprise_root": str(enterprise)},
    )

    assert _upgrade("--workspace", str(tmp_path)) == 0

    assert (engagement / "current.txt").exists()
    assert not (enterprise / "current.txt").exists()


def test_a_tree_with_the_operators_own_changes_is_written_and_not_committed(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    (engagement / "notes.txt").write_text("the operator's own work", encoding="utf-8")
    head = _git(engagement, "rev-parse", "HEAD")

    assert _upgrade("--repo-root", str(engagement)) == 0

    assert (engagement / "current.txt").exists()
    assert _git(engagement, "rev-parse", "HEAD") == head, "the operator's change was folded into a commit"
    assert "already had changes" in capsys.readouterr().err


def test_a_repository_inside_another_is_written_and_not_committed(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    outer = tmp_path / "product"
    _init_repo(outer)
    inner = outer / "engagements" / "eng"
    inner.mkdir(parents=True)
    (inner / "legacy.txt").write_text("hello", encoding="utf-8")
    _git(outer, "add", "-A")
    _git(outer, "commit", "-q", "-m", "nested engagement")
    head = _git(outer, "rev-parse", "HEAD")

    assert _upgrade("--repo-root", str(inner)) == 0

    assert (inner / "current.txt").exists()
    assert _git(outer, "rev-parse", "HEAD") == head, "a commit was made in somebody else's repository"
    assert "not its own repository" in capsys.readouterr().err


# A locked index: the commit the run promises cannot be made (B180). On a repository whose `.git/index.lock`
# a killed git process had left behind, the upgrade wrote every step, raised from the staging call as a
# traceback, and a repeat then found nothing to apply and a tree it would not commit.


def _lock_the_index(repo: Path) -> Path:
    lock = repo / ".git" / "index.lock"
    lock.write_text("", encoding="utf-8")
    return lock


def test_a_repository_that_cannot_be_committed_to_is_refused_before_anything_is_written(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    lock = _lock_the_index(engagement)

    assert _upgrade("--repo-root", str(engagement)) == cli.EXIT_INFRASTRUCTURE_FAILURE

    assert not (engagement / "current.txt").exists(), "the upgrade wrote to a repository it could not commit to"
    err = capsys.readouterr().err
    assert "nothing was written" in err and str(lock) in err


def _an_upgrade_whose_commit_git_refused(engagement: Path, monkeypatch) -> Path:  # type: ignore[no-untyped-def]
    """The lock appears after the question was asked: the steps write, and staging is refused."""
    lock = _lock_the_index(engagement)
    with monkeypatch.context() as unseen:
        unseen.setattr(tiers, "commit_obstacle", lambda _root: None)
        assert _upgrade("--repo-root", str(engagement)) == cli.EXIT_PARTIAL_APPLY
    return lock


def test_a_refused_commit_is_reported_and_a_repeat_makes_it(tmp_path: Path, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    head = _git(engagement, "rev-parse", "HEAD")

    lock = _an_upgrade_whose_commit_git_refused(engagement, monkeypatch)

    assert (engagement / "current.txt").exists() and _git(engagement, "rev-parse", "HEAD") == head
    err = capsys.readouterr().err
    assert "NOT committed" in err and "index.lock" in err and "Traceback" not in err

    lock.unlink()
    assert _upgrade("--repo-root", str(engagement)) == 0

    assert _clean(engagement), "the repeat left the first run's output in the working tree"
    assert _git(engagement, "log", "-1", "--format=%s").startswith("Upgrade the persisted repository format")
    assert _git(engagement, "rev-parse", "HEAD~1") == head


def test_a_repeat_does_not_commit_what_the_operator_added_since(tmp_path: Path, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    head = _git(engagement, "rev-parse", "HEAD")
    _an_upgrade_whose_commit_git_refused(engagement, monkeypatch).unlink()
    (engagement / "notes.txt").write_text("the operator's own work", encoding="utf-8")
    capsys.readouterr()

    assert _upgrade("--repo-root", str(engagement)) == 0

    assert _git(engagement, "rev-parse", "HEAD") == head, "the operator's change was folded into a commit"
    assert "already had changes" in capsys.readouterr().err


# An abandoned lock (B217): empty, lying for hours, and no process of the machine holds it or works in the
# repository. The upgrade removes it, says so, and goes on; the lock just taken above is still refused.


def test_an_abandoned_index_lock_is_removed_and_the_upgrade_goes_on(tmp_path: Path, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    lock = _lock_the_index(engagement)
    hours_ago = time.time() - 3 * 3600
    os.utime(lock, (hours_ago, hours_ago))
    table = tmp_path / "proc" / "11"
    (table / "fd").mkdir(parents=True)
    (table / "comm").write_text("sleep\n", encoding="utf-8")
    (table / "cwd").symlink_to(tmp_path)
    monkeypatch.setattr(locks, "_PROC", tmp_path / "proc")

    assert _upgrade("--repo-root", str(engagement)) == 0

    assert not lock.exists() and _clean(engagement)
    assert _git(engagement, "log", "-1", "--format=%s").startswith("Upgrade the persisted repository format")
    assert f"removed the abandoned index lock {lock}" in capsys.readouterr().err


def test_a_refused_lock_is_named_with_since_when_and_how_it_goes(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    lock = _lock_the_index(engagement)

    assert _upgrade("--repo-root", str(engagement)) == cli.EXIT_INFRASTRUCTURE_FAILURE

    err = capsys.readouterr().err
    assert f"{lock} exists since " in err and f"rm {lock}" in err


# A clone ahead of or behind the branch it tracks (B217): the upgrade's own commit leaves a clean clone
# ahead of its remote, and a backend that only pulls that clone then refuses to synchronise it.


def _tracking_a_remote(repo: Path, tmp_path: Path) -> Path:
    origin = tmp_path / f"{repo.name}-origin.git"
    _git(tmp_path, "clone", "-q", "--bare", str(repo), str(origin))
    _git(repo, "remote", "add", "origin", str(origin))
    _git(repo, "fetch", "-q", "origin")
    branch = _git(repo, "rev-parse", "--abbrev-ref", "HEAD").strip()
    _git(repo, "branch", "-q", f"--set-upstream-to=origin/{branch}")
    return origin


def _off_their_remote(capsys) -> tuple[list[dict[str, object]], str]:  # type: ignore[no-untyped-def]
    said = capsys.readouterr()
    return json.loads(said.out)["clones_off_their_remote"], said.err


def test_the_upgrade_says_that_its_commit_leaves_a_clone_ahead_of_its_remote(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, _ = _lagging_deployment(tmp_path)
    _tracking_a_remote(engagement, tmp_path)
    upstream = _git(engagement, "rev-parse", "--abbrev-ref", "@{upstream}").strip()

    assert cli.main_upgrade(["--repo-root", str(engagement), "--json"], registry=_repo_registry()) == 0
    before, _err = _off_their_remote(capsys)
    assert _upgrade("--repo-root", str(engagement), "--json") == 0
    after, err = _off_their_remote(capsys)

    assert before == [], "a clone level with its remote is not named"
    assert after == [{"root": str(engagement.resolve()), "upstream": upstream, "ahead": 1, "behind": 0}]
    assert f"1 commit(s) ahead of {upstream}" in err and f"git -C {engagement.resolve()} push" in err


def test_a_clone_behind_its_remote_is_named_whether_or_not_it_is_written(tmp_path: Path, capsys) -> None:  # type: ignore[no-untyped-def]
    engagement, enterprise = _lagging_deployment(tmp_path)
    origin = _tracking_a_remote(enterprise, tmp_path)
    upstream = _git(enterprise, "rev-parse", "--abbrev-ref", "@{upstream}").strip()
    elsewhere = tmp_path / "elsewhere"
    _git(tmp_path, "clone", "-q", str(origin), str(elsewhere))
    (elsewhere / "more.txt").write_text("work published from elsewhere", encoding="utf-8")
    _git(elsewhere, "add", "-A")
    _git(elsewhere, "-c", "user.email=t@t.com", "-c", "user.name=T", "commit", "-q", "-m", "more")
    _git(elsewhere, "push", "-q", "origin", "HEAD")
    _git(enterprise, "fetch", "-q", "origin")

    assert cli.main_upgrade(
        ["--repo-root", str(engagement), "--enterprise-root", str(enterprise), "--json"], registry=_repo_registry(),
    ) == 0
    named, err = _off_their_remote(capsys)

    assert named == [{"root": str(enterprise.resolve()), "upstream": upstream, "ahead": 0, "behind": 1}]
    assert f"1 commit(s) behind {upstream}" in err
