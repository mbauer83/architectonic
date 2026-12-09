"""A duplicate declaration refuses both the served repository and its verifier."""

import asyncio
from argparse import Namespace
from pathlib import Path

import pytest

from src.infrastructure.backend._not_servable import RepositoryNotServable
from src.infrastructure.backend._startup_repository import initialise_repo
from src.infrastructure.mcp.artifact_mcp.verify_tools import artifact_verify


@pytest.fixture
def duplicate_tiers(tmp_path: Path) -> tuple[Path, Path]:
    engagement, enterprise = tmp_path / "engagement", tmp_path / "enterprise"
    for root in (enterprise, engagement):
        declarations = root / ".arch-repo" / "specializations.yaml"
        declarations.parent.mkdir(parents=True)
        declarations.write_text(
            "specializations:\n"
            "  entity:\n"
            "    application-component:\n"
            "      - slug: managed-component\n"
            "        name: Managed Component\n",
            encoding="utf-8",
        )
    return engagement, enterprise


def _assert_both_files_named(error: BaseException, roots: tuple[Path, Path]) -> None:
    for root in roots:
        assert str(root / ".arch-repo" / "specializations.yaml") in str(error)


def test_duplicate_specialization_refuses_startup(
    duplicate_tiers: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "src.infrastructure.backend.startup_reconciliation.forget_interrupted_worktrees", lambda _roots: None,
    )
    with pytest.raises(RepositoryNotServable, match="Duplicate specialization .*managed-component") as caught:
        initialise_repo(*duplicate_tiers, Namespace(admin_mode=False, read_only=False))
    _assert_both_files_named(caught.value, duplicate_tiers)


def test_duplicate_specialization_refuses_verifier(
    duplicate_tiers: tuple[Path, Path], monkeypatch: pytest.MonkeyPatch,
) -> None:
    engagement, enterprise = duplicate_tiers
    monkeypatch.setenv("ARCH_ENTERPRISE_ROOT", str(enterprise))
    with pytest.raises(ValueError, match="Duplicate specialization .*managed-component") as caught:
        asyncio.run(artifact_verify(repo_root=str(engagement), repo_scope="both"))
    _assert_both_files_named(caught.value, duplicate_tiers)
