"""An upgrade says which existing artifacts this version's verification rules refuse.

A release can hold content to a rule an earlier release did not apply. Nothing about the format
changes, so no upgrade step has a finding and the upgrade used to answer "current" while the first
verification after it answered errors. The report now carries, per repository, the artifacts that
verify with an error — by path, rule code and the rule's sentence — and states that they are findings
of the rules on existing content, that they are not format steps, and that nothing was changed for
them. The enterprise tier a deployment leaves alone is reported the same way, a clean repository in
one line, and `--json` carries the same rows.

The fixture is the case that prompted it: a diagram recording an entity it neither draws nor binds.
"""

from __future__ import annotations

import json
import subprocess
from pathlib import Path

import pytest

from src.infrastructure.cli import arch_repair_upgrade as cli
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.software_update.rehearsal import verdict_from_report
from tests.cli.test_arch_repair_upgrade_deployment import _repo_registry


@pytest.fixture(autouse=True)
def _no_real_backend(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "probe_backend_url", lambda *_a, **_k: False)


def _git(repo: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=repo, capture_output=True, text=True, check=True).stdout


def _repository(root: Path) -> Path:
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    return root


def _committed(root: Path) -> Path:
    _git(root, "init", "-q")
    _git(root, "config", "user.email", "t@t.com")
    _git(root, "config", "user.name", "T")
    _git(root, "add", "-A")
    _git(root, "commit", "-q", "--allow-empty", "-m", "init")
    return root


def _element(repo: Path, name: str) -> str:
    made = mcp.artifact_create_entity(
        artifact_type="application-component", name=name, dry_run=False, repo_root=str(repo)
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _diagram_recording_an_entity_it_neither_draws_nor_binds(repo: Path) -> tuple[Path, str]:
    """An activity diagram with one bound lane, and a second entity on its record that nothing binds."""
    handler, bystander = _element(repo, "Request Handler"), _element(repo, "Bystander")
    made = mcp.artifact_create_diagram(
        diagram_type="activity", name="Handle a Request",
        diagram_entities={
            "swimlane": [{"id": "ln1", "label": "Handler", "binding": {"target": {"entity_id": handler}}}],
            "action": [{"id": "a1", "label": "Receive"}],
        },
        diagram_connections=[{"id": "c1", "conn_type": "step-in-lane", "source": "a1", "target": "ln1"}],
        dry_run=False, repo_root=str(repo),
    )
    assert made["wrote"], made["verification"]
    path = next((repo / "diagram-catalog" / "diagrams").rglob(f"{made['artifact_id']}.puml"))
    text = path.read_text(encoding="utf-8")
    path.write_text(text.replace("entity-ids-used:\n", f"entity-ids-used:\n- {bystander}\n", 1), encoding="utf-8")
    return path, bystander


@pytest.fixture()
def refused(tmp_path: Path) -> tuple[Path, Path, str]:
    """A repository holding one refused diagram: (root, the diagram's path, the unbound entity's id)."""
    root = _repository(tmp_path / "engagements" / "ENG-T" / "architecture-repository")
    path, bystander = _diagram_recording_an_entity_it_neither_draws_nor_binds(root)
    return _committed(root), path, bystander


def _json_report(capsys: pytest.CaptureFixture[str], *args: str) -> dict:
    capsys.readouterr()
    assert cli.main_upgrade([*args, "--json"], registry=_repo_registry()) == 0
    return json.loads(capsys.readouterr().out)


def test_a_dry_run_names_the_refused_artifact_by_path_code_and_remedy(
    refused: tuple[Path, Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, path, bystander = refused
    capsys.readouterr()

    assert cli.main_upgrade(["--repo-root", str(root)], registry=_repo_registry()) == 0

    captured = capsys.readouterr()
    assert "Findings of the current rules" in captured.out
    assert "not format steps" in captured.out and "changed nothing for them" in captured.out
    assert path.relative_to(root).as_posix() in captured.out
    finding = next(line for line in captured.out.splitlines() if line.strip().startswith("E309:"))
    assert bystander in finding and "take it off entity-ids-used" in finding, "the rule's own remedy"
    assert "takes minutes on a large repository" in captured.err, "the cost is stated before the pass runs"


def test_the_json_report_carries_the_same_rows(
    refused: tuple[Path, Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, path, bystander = refused

    findings = _json_report(capsys, "--repo-root", str(root))["rule_findings"]

    assert findings["content_changed"] is False and "not format steps" in findings["note"]
    (repository,) = findings["repositories"]
    assert repository["repo_root"] == str(root) and repository["tier"] == "maintained"
    assert repository["errors"] == 1 and repository["unverifiable"] is None
    (artifact,) = repository["artifacts"]
    assert artifact["path"] == path.relative_to(root).as_posix()
    (finding,) = artifact["findings"]
    assert finding["code"] == "E309" and bystander in finding["message"]


def test_a_commit_reports_them_and_changes_nothing_for_them(
    refused: tuple[Path, Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, path, _ = refused
    before = path.read_text(encoding="utf-8")

    report = _json_report(capsys, "--repo-root", str(root), "--commit")

    assert report["outcome"] == "success", "a rule finding is a report, never the upgrade's outcome"
    assert [a["path"] for a in report["rule_findings"]["repositories"][0]["artifacts"]] == [
        path.relative_to(root).as_posix()
    ]
    assert path.read_text(encoding="utf-8") == before
    assert path.relative_to(root).as_posix() not in _git(root, "log", "--name-only", "--format=", "HEAD~1..HEAD")


def test_a_clean_repository_says_so_in_one_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    root = _repository(tmp_path / "engagements" / "ENG-T" / "architecture-repository")
    _element(root, "Request Handler")
    _committed(root)
    capsys.readouterr()

    assert cli.main_upgrade(["--repo-root", str(root)], registry=_repo_registry()) == 0

    out = capsys.readouterr().out
    section = out.split("Findings of the current rules")[1].strip().splitlines()
    assert section == [f"{root}: every artifact verifies without an error under this version's rules"]


def test_the_enterprise_tier_left_alone_is_reported_the_same_way(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    engagement = _repository(tmp_path / "engagements" / "ENG-T" / "architecture-repository")
    _element(engagement, "Request Handler")
    _committed(engagement)
    enterprise = _repository(tmp_path / "upstream-tier")
    path, _ = _diagram_recording_an_entity_it_neither_draws_nor_binds(enterprise)
    _committed(enterprise)

    findings = _json_report(capsys, "--repo-root", str(engagement), "--enterprise-root", str(enterprise))

    by_root = {r["repo_root"]: r for r in findings["rule_findings"]["repositories"]}
    assert by_root[str(engagement)]["tier"] == "maintained" and by_root[str(engagement)]["errors"] == 0
    upstream = by_root[str(enterprise)]
    assert upstream["tier"] == "enterprise_left_alone"
    assert [(a["path"], [f["code"] for f in a["findings"]]) for a in upstream["artifacts"]] == [
        (path.relative_to(enterprise).as_posix(), ["E309"])
    ]


def test_the_pass_can_be_left_out(refused: tuple[Path, Path, str], capsys: pytest.CaptureFixture[str]) -> None:
    root, _, _ = refused

    report = _json_report(capsys, "--repo-root", str(root), "--skip-rule-findings")

    assert report["rule_findings"] is None, "not looked at is not the same answer as clean"


def test_the_rehearsal_before_an_update_carries_the_count_and_never_blocks_on_it(
    refused: tuple[Path, Path, str], capsys: pytest.CaptureFixture[str]
) -> None:
    root, _, _ = refused

    verdict = verdict_from_report(_json_report(capsys, "--repo-root", str(root)))

    assert verdict.refused_by_rules == (f"{root}: 1 error(s) in 1 artifact(s)",)
    assert verdict.clear, "content the rules refuse is the authors' to correct, not a reason to stay behind"
