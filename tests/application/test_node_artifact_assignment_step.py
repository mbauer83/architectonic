"""Format 17: a technology node's aggregation of an artifact becomes its assignment — over a repository holding
one (retyped, its description kept, the diagram recording it respelled and drawn again, the repository
verifying), one holding none, and one already upgraded; and a second run finds nothing.

The repository holding one is made as 0.13.0 made it: the relation was written through the product as an
assignment and then spelled as the aggregation every earlier release permitted, because the current catalogue
refuses to write it.
"""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.repository_upgrade.apply import apply_repository
from src.application.repository_upgrade.registry import StepRegistry, build_registry
from src.application.repository_upgrade.steps.node_artifact_assignment import NodeArtifactAssignmentStep
from src.domain.repository.frontmatter import parse_frontmatter
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter
from tests.support.authoring_flows import verification_errors

_STEP = "d23-node-artifact-aggregation-assigned"
_DESCRIPTION = "The container holds the image it runs."


def _entity(repo: Path, artifact_type: str, name: str) -> str:
    made = mcp.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(repo))
    assert made["wrote"], made
    return str(made["artifact_id"])


def _repository(root: Path, *, deployed: bool) -> tuple[Path, str, str]:
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    (root / ".arch-repo").mkdir(parents=True)
    node = _entity(root, "technology-node", "App Container")
    artifact = _entity(root, "artifact", "Container Image")
    if deployed:
        added = mcp.artifact_add_connection(
            source_entity=node, connection_type="archimate-assignment", target_entity=artifact,
            description=_DESCRIPTION, dry_run=False, repo_root=str(root),
        )
        assert added["wrote"], added
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-technology", name="Deployment", entity_ids=[node, artifact],
        dry_run=False, repo_root=str(root),
    )
    assert made["wrote"], made
    return root, node, artifact


def _as_released(root: Path) -> None:
    """Spell the stored assignment as the aggregation 0.13.0 permitted, in the model and the diagram."""
    for path in [*root.rglob("*.outgoing.md"), *root.rglob("*.puml")]:
        text = path.read_text(encoding="utf-8")
        path.write_text(text.replace("archimate-assignment", "archimate-aggregation"), encoding="utf-8")


def _only_this_step() -> StepRegistry:
    registry = StepRegistry()
    registry.register(NodeArtifactAssignmentStep())
    return registry


def _upgrade(root: Path, registry: StepRegistry | None = None):  # noqa: ANN202
    return apply_repository(
        FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root),
        registry=registry or _only_this_step(), software_version="0.0.0-test",
    )


def _diagram(root: Path) -> dict[str, object]:
    return parse_frontmatter(next((root / "diagram-catalog" / "diagrams").rglob("*.puml")).read_text("utf-8"))


@pytest.fixture()
def released(tmp_path: Path) -> tuple[Path, str, str]:
    root, node, artifact = _repository(tmp_path / "engagements" / "ENG-T" / "architecture-repository", deployed=True)
    _as_released(root)
    return root, node, artifact


def test_a_released_aggregation_is_found_and_refused_by_the_current_rules(released) -> None:
    root, _node, _artifact = released

    findings = NodeArtifactAssignmentStep().detect(FilesystemRepoUpgradeView(root))

    assert [one.auto_migratable for one in findings] == [True]
    assert verification_errors(root), "the fixture must hold what the current catalogue refuses"


def test_the_aggregation_becomes_an_assignment_with_its_description_and_its_diagram(released) -> None:
    root, node, artifact = released

    report = _upgrade(root)

    assert report.applied_steps_after == (_STEP,)
    outgoing = next(root.rglob("*.outgoing.md")).read_text(encoding="utf-8")
    assert "archimate-aggregation" not in outgoing and "archimate-assignment" in outgoing
    assert _DESCRIPTION in outgoing
    listed = [str(one) for one in _diagram(root).get("connection-ids-used") or ()]
    assert any(one.endswith("@@archimate-assignment") for one in listed), listed
    assert not any(one.endswith("@@archimate-aggregation") for one in listed), listed
    assert verification_errors(root) == frozenset()


def test_a_second_run_finds_nothing(released) -> None:
    root, _node, _artifact = released
    _upgrade(root)

    assert NodeArtifactAssignmentStep().detect(FilesystemRepoUpgradeView(root)) == []
    assert _upgrade(root).results == () or all(not r.findings for r in _upgrade(root).results)


def test_a_repository_holding_none_has_nothing_to_retype(tmp_path: Path) -> None:
    root, _node, _artifact = _repository(tmp_path / "r", deployed=False)

    assert NodeArtifactAssignmentStep().detect(FilesystemRepoUpgradeView(root)) == []


def test_an_already_upgraded_repository_has_nothing_to_retype(tmp_path: Path) -> None:
    root, _node, _artifact = _repository(tmp_path / "r", deployed=True)
    before = {path: path.read_bytes() for path in root.rglob("*") if path.is_file() and ".arch-repo" not in path.parts}

    assert NodeArtifactAssignmentStep().detect(FilesystemRepoUpgradeView(root)) == []
    _upgrade(root)
    assert {path: path.read_bytes() for path in before} == before


def test_the_step_is_registered_and_announced() -> None:
    assert _STEP in [step.id for step in build_registry().steps()]


def _second_diagram(root: Path, node: str) -> str:
    made = mcp.artifact_create_diagram(
        diagram_type="archimate-technology", name="Hosts only", entity_ids=[node], dry_run=False, repo_root=str(root),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _deployment(root: Path) -> Path:
    return next(d for d in (root / "diagram-catalog" / "diagrams").rglob("*.puml") if "deployment" in d.name)


def _kept_as_drawn(diagram: Path) -> None:
    """The body as an earlier renderer drew it, which the current one reads as written by hand."""
    text = diagram.read_text(encoding="utf-8")
    diagram.write_text(text.replace("\n---\n", "\nmanual-layout: true\n---\n", 1), encoding="utf-8")


@pytest.mark.parametrize("by_hand", [False, True], ids=["drawn-by-the-product", "kept-as-drawn"])
def test_the_report_names_each_diagram_showing_a_retyped_pair_and_how_to_draw_it_again(released, by_hand) -> None:
    """Owner, 2026-12-12: the step retypes and lists, it does not redraw. One diagram shows the pair, one does not;
    the one showing it is drawn again where the product draws its body, and kept as drawn where it does not."""
    root, node, _artifact = released
    elsewhere = _second_diagram(root, node)
    showing = _deployment(root).name.removesuffix(".puml")
    if by_hand:
        _kept_as_drawn(_deployment(root))

    [finding] = NodeArtifactAssignmentStep().detect(FilesystemRepoUpgradeView(root))
    report = _upgrade(root)

    assert f"Deployment ({showing})" in finding.description
    assert "Hosts only" not in finding.description and elsewhere not in finding.description
    [outcome] = [one for one in report.results if one.finding.step_id == _STEP]
    detail = outcome.detail or ""
    assert f"Deployment ({showing})" in detail and elsewhere not in detail
    redraw = ("manual_layout false", "artifact_edit_diagram", "PUT /api/diagrams/{id}", "Draw automatically")
    assert all(part in detail for part in redraw) == by_hand, detail
    if by_hand:
        kept = parse_frontmatter(_deployment(root).read_text(encoding="utf-8"))
        assert kept.get("manual-layout") is True, "the step lists a body kept as drawn; it does not redraw it"


def test_a_diagram_kept_as_drawn_is_drawn_again_as_the_report_says(released) -> None:
    """The report's MCP route, followed: the body is given up and drawn again for the assignment."""
    root, _node, _artifact = released
    _kept_as_drawn(_deployment(root))
    _upgrade(root)
    diagram = _deployment(root).name.removesuffix(".puml")

    answer = mcp.artifact_edit_diagram(artifact_id=diagram, manual_layout=False, dry_run=False, repo_root=str(root))

    assert answer["wrote"], answer
    text = _deployment(root).read_text(encoding="utf-8")
    assert parse_frontmatter(text).get("manual-layout") is not True
    assert "archimate-aggregation" not in text and "Aggregation" not in text
    assert verification_errors(root) == frozenset()
