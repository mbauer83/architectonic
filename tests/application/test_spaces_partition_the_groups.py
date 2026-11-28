"""Spaces: every group is in exactly one, an upgrade seeds them from group slugs, and no file moves. [4.1, 4.2]"""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

import pytest

from src.application.group_registry import load_group_registry, registry_to_yaml
from src.application.repository_upgrade.steps.spaces_seeded_from_groups import SpacesSeededFromGroupsStep
from src.application.verification._space_partition_rule import SpacePartitionContribution
from src.domain.repository.groups import GroupEntry, GroupRegistry, SpaceEntry
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_BEFORE_SPACES = """\
# The groups of this repository.
model-projects:
- slug: payments
  id: GRP@1782219058.rSYVsT
  name: Payments   # keep this comment
  default: true
- slug: platform
  id: GRP@1782219059.aaaaaa
  name: Platform
diagram-collections:
- slug: payments
  id: GRP@1782278447.nvuXSU
  name: Payments
- id: GRP@1782278448.bbbbbb
  slug: "landscape"
  name: Landscape
document-collections: []
"""


def _repository(tmp_path: Path, content: str) -> Path:
    (tmp_path / ".arch-repo").mkdir(parents=True, exist_ok=True)
    (tmp_path / ".arch-repo" / "groups.yaml").write_text(content, encoding="utf-8")
    return tmp_path


def _upgraded(root: Path) -> None:
    step, view = SpacesSeededFromGroupsStep(), FilesystemRepoUpgradeView(root)
    step.apply(view, FilesystemRepoUpgradeWriter(root), step.detect(view))


def _findings(root: Path) -> list[str]:
    result = SimpleNamespace(issues=[])
    SpacePartitionContribution().run(SimpleNamespace(location=str(root)), result)
    return [issue.message for issue in result.issues]


class TestTheUpgrade:
    def test_every_group_joins_the_space_of_its_slug_and_slugs_shared_across_kinds_share_a_space(
        self, tmp_path: Path,
    ) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)

        _upgraded(root)

        registry = load_group_registry(root)
        assert {space.slug for space in registry.spaces} == {"payments", "platform", "landscape"}
        assert registry.space_of("model-project", "payments") == "payments"
        assert registry.space_of("diagram-collection", "payments") == "payments"
        assert registry.space_of("diagram-collection", "landscape") == "landscape"
        assert all(space.id.startswith("SPC@") for space in registry.spaces)

    def test_a_second_run_finds_nothing_and_changes_nothing(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)
        once = (root / ".arch-repo" / "groups.yaml").read_text(encoding="utf-8")

        assert SpacesSeededFromGroupsStep().detect(FilesystemRepoUpgradeView(root)) == []
        _upgraded(root)

        assert (root / ".arch-repo" / "groups.yaml").read_text(encoding="utf-8") == once

    def test_what_it_has_no_opinion_about_stays_byte_for_byte(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)

        assert_step_preserves_unknown_content(
            SpacesSeededFromGroupsStep(), FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root),
            location=".arch-repo/groups.yaml", unknown_marker="# keep this comment",
        )
        after = (root / ".arch-repo" / "groups.yaml").read_text(encoding="utf-8")
        assert after.startswith("# The groups of this repository.\n")
        assert "document-collections: []\n" in after

    def test_a_group_already_in_a_space_keeps_it_and_only_the_others_are_placed(self, tmp_path: Path) -> None:
        placed = _BEFORE_SPACES.replace(
            "  name: Platform\n", "  name: Platform\n  space: core\n",
        ) + "spaces:\n- slug: core\n  id: SPC@1.core\n  name: Core\n"
        root = _repository(tmp_path, placed)

        _upgraded(root)

        registry = load_group_registry(root)
        assert registry.space_of("model-project", "platform") == "core"
        assert registry.space_of("model-project", "payments") == "payments"
        assert {space.slug for space in registry.spaces} == {"core", "payments", "landscape"}

    def test_a_repository_without_a_group_file_has_nothing_to_upgrade(self, tmp_path: Path) -> None:
        assert SpacesSeededFromGroupsStep().detect(FilesystemRepoUpgradeView(tmp_path)) == []

    def test_no_file_moves(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        kept = root / "projects" / "payments" / "model" / "x.md"
        kept.parent.mkdir(parents=True)
        kept.write_text("x")
        before = sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file())

        _upgraded(root)

        assert sorted(str(path.relative_to(root)) for path in root.rglob("*") if path.is_file()) == before


class TestTheVerifierRule:
    def test_an_upgraded_repository_has_no_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)

        assert _findings(root) == []

    def test_a_group_in_no_space_is_a_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)
        groups = root / ".arch-repo" / "groups.yaml"
        groups.write_text(groups.read_text().replace("  space: platform\n", ""), encoding="utf-8")

        (finding,) = _findings(root)

        assert "'platform' (model-project) is in no space" in finding

    def test_a_group_in_two_spaces_is_a_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)
        groups = root / ".arch-repo" / "groups.yaml"
        again = "- slug: platform\n  id: GRP@1782219060.cccccc\n  name: Platform again\n  space: payments\n"
        groups.write_text(
            groups.read_text().replace("diagram-collections:\n", again + "diagram-collections:\n"), encoding="utf-8",
        )

        findings = _findings(root)

        assert any("'platform' (model-project) is declared in more than one space" in finding for finding in findings)

    def test_a_group_naming_a_space_nobody_declared_is_a_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)
        groups = root / ".arch-repo" / "groups.yaml"
        groups.write_text(groups.read_text().replace("  space: platform\n", "  space: nowhere\n"), encoding="utf-8")

        (finding,) = _findings(root)

        assert "names the space 'nowhere', which is not declared" in finding

    def test_a_repository_from_before_spaces_is_told_by_the_upgrade_not_by_every_verification(
        self, tmp_path: Path,
    ) -> None:
        assert _findings(_repository(tmp_path, _BEFORE_SPACES)) == []

    def test_uncategorized_is_in_no_space_and_that_is_no_finding(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)

        registry = load_group_registry(root)

        assert registry.space_of("model-project", "uncategorized") is None
        assert _findings(root) == []


class TestTheRegistryIsWrittenAndReadAlike:
    """The writer and the reader of `groups.yaml` are held to each other, over what the syntax permits."""

    @pytest.mark.parametrize("space", ["", "payments"])
    def test_a_group_and_its_space_survive_the_round_trip(self, tmp_path: Path, space: str) -> None:
        registry = GroupRegistry(
            model_projects=(GroupEntry(slug="payments", id="GRP@1.a", name="Payments", space=space),),
            diagram_collections=(
                GroupEntry(slug="payments", id="GRP@1.b", name="Payments", type_filter=("archimate",), space=space),
            ),
            spaces=(SpaceEntry(slug="payments", id="SPC@1.c", name="Payments", description="Money in and out"),),
        )

        read = load_group_registry(_repository(tmp_path, registry_to_yaml(registry)))

        assert read.spaces == registry.spaces
        assert read.find("model-project", "payments") == registry.model_projects[0]
        assert read.find("diagram-collection", "payments") == registry.diagram_collections[0]


class TestANewGroup:
    """Owner, 2026-11-28: creating a content group never creates a space, and never joins one by itself.
    Which space a group is in is an administrator's decision, made separately."""

    def test_it_is_in_no_space_and_declares_none_and_the_repository_says_so(self, tmp_path: Path) -> None:
        from src.infrastructure.write.artifact_write.group_ops import group_create

        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)
        before = {space.slug for space in load_group_registry(root).spaces}

        group_create(root, axis="model-project", slug="billing", name="Billing")
        group_create(root, axis="document-collection", slug="payments", name="Payments")

        registry = load_group_registry(root)
        assert {space.slug for space in registry.spaces} == before
        assert registry.space_of("model-project", "billing") is None
        assert registry.space_of("document-collection", "payments") is None, "not even a space of its own name"
        assert sorted(_findings(root)) == [
            "Group 'billing' (model-project) is in no space; only a role on the whole repository reaches it",
            "Group 'payments' (document-collection) is in no space; only a role on the whole repository reaches it",
        ]

    def test_a_repository_without_spaces_gets_none_from_creating_a_group(self, tmp_path: Path) -> None:
        from src.infrastructure.write.artifact_write.group_ops import group_create

        root = _repository(tmp_path, _BEFORE_SPACES)

        group_create(root, axis="model-project", slug="billing", name="Billing")

        assert load_group_registry(root).spaces == ()


class TestWhatASpaceHolds:
    """[4.3] The one reading of which groups a space holds, by the kind of artifact filed in them."""

    def test_groups_by_kind_with_entities_and_their_connections_together(self, tmp_path: Path) -> None:
        root = _repository(tmp_path, _BEFORE_SPACES)
        _upgraded(root)

        held = load_group_registry(root).space_content()

        assert held["payments"] == {
            "entity": frozenset({"payments"}), "connection": frozenset({"payments"}),
            "diagram": frozenset({"payments"}),
        }
        assert held["landscape"] == {"diagram": frozenset({"landscape"})}

    def test_a_space_no_group_names_is_still_named_and_holds_nothing(self) -> None:
        registry = GroupRegistry(spaces=(SpaceEntry(slug="empty", id="SPC@1.e", name="Empty"),))

        assert registry.space_content() == {"empty": {}}

    def test_a_group_in_no_space_is_held_by_none(self, tmp_path: Path) -> None:
        held = load_group_registry(_repository(tmp_path, _BEFORE_SPACES)).space_content()

        assert held == {}
