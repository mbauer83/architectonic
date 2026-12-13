"""A promotion into an enterprise repository that is no git repository is refused, saying what to do.

Promoted work goes onto a working branch of the enterprise repository. Where that directory was not a git
repository, `ensure_working_branch` raised a `RuntimeError` from `git checkout -b`, the request answered 500 and
the page said only "The request could not be completed." It is a state of the deployment the user can change,
so it is a typed refusal — a 409 whose message says what is wrong and what to do — and nothing is copied.
"""

from __future__ import annotations

import shutil

import pytest

from src.infrastructure.git.enterprise_branch_lifecycle import EnterpriseNotARepository, ensure_working_branch
from tests.support.git_workflow_fixtures import git
from tests.support.promotion_relation_fixtures import DIRECTED, PROMOTED


def test_execute_answers_a_conflict_that_says_to_make_it_a_repository(relations_workspace) -> None:
    client, _engagement, enterprise, _repo = relations_workspace
    shutil.rmtree(enterprise / ".git")
    held_before = sorted(path.relative_to(enterprise) for path in enterprise.rglob("*.md"))

    answer = client.post("/api/promote/execute", json={
        "entity_ids": [PROMOTED], "relation_outcomes": {DIRECTED: "downgrade"}, "dry_run": False,
    })

    assert answer.status_code == 409, answer.text
    detail = answer.json()["detail"]
    assert detail["code"] == "conflict"
    assert "not a git repository" in detail["message"]
    assert "git init" in detail["message"]
    assert sorted(path.relative_to(enterprise) for path in enterprise.rglob("*.md")) == held_before


def test_a_directory_inside_another_repository_is_not_branched(tmp_path) -> None:
    outer = tmp_path / "product"
    inner = outer / "enterprise-repository"
    inner.mkdir(parents=True)
    git(outer, "init", "-q", "--initial-branch=main")
    identity = ("-c", "user.name=T", "-c", "user.email=t@example.invalid")
    git(outer, *identity, "commit", "-q", "--allow-empty", "-m", "product")

    with pytest.raises(EnterpriseNotARepository):
        ensure_working_branch(inner)

    assert git(outer, "branch", "--show-current").strip() == "main"
