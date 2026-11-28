"""An engagement's name is the one the workspace configuration declares it under. [1.5, 4b.1a]

The name is what its addresses carry, what a token's scope names and what a role assignment is made on.
It was read by comparing the served root with each declared engagement's path resolved against the
wrong directory, so no declared engagement was ever recognised and every backend called its engagement
by its repository directory — `architecture-repository`, for any engagement in the standard layout.
"""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from src.infrastructure.backend.server_roots import served_engagement_name


@pytest.fixture
def workspace(tmp_path: Path) -> Path:
    config = {
        "enterprise": {"local": "enterprise-repository"},
        "engagements": {
            "active": "ENG-A",
            "available": {
                "ENG-A": {"local": "engagements/ENG-A/architecture-repository"},
                "ENG-B": {"local": "engagements/ENG-B/architecture-repository"},
            },
        },
    }
    (tmp_path / "arch-workspace.yaml").write_text(yaml.safe_dump(config), encoding="utf-8")
    return tmp_path


class TestWhatAnEngagementIsCalled:
    """The name its addresses, its tokens' scopes and its role assignments carry."""

    def test_by_the_name_the_workspace_declares_it_under(self, workspace: Path) -> None:
        root = workspace / "engagements" / "ENG-B" / "architecture-repository"
        declared = yaml.safe_load((workspace / "arch-workspace.yaml").read_text(encoding="utf-8"))
        declared["engagements"]["available"]["Billing"] = declared["engagements"]["available"].pop("ENG-B")
        (workspace / "arch-workspace.yaml").write_text(yaml.safe_dump(declared), encoding="utf-8")

        assert served_engagement_name(root, start=workspace) == "Billing"

    def test_an_undeclared_one_by_its_place_in_the_layout_and_not_by_its_repository_directory(
        self, tmp_path: Path,
    ) -> None:
        root = tmp_path / "engagements" / "ENG-C" / "architecture-repository"

        assert served_engagement_name(root, start=tmp_path) == "ENG-C"

    def test_a_root_outside_the_layout_by_its_directory(self, tmp_path: Path) -> None:
        assert served_engagement_name(tmp_path / "somewhere" / "my-model", start=tmp_path) == "my-model"
