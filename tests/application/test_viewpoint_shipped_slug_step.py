"""A repository viewpoint whose slug the product starts to ship is settled by the upgrade.

The failure it repairs: the catalogue merges tiers by slug and refuses one two tiers define, so a
release shipping a slug a repository already used made that repository's catalogue unloadable.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
import yaml  # type: ignore[import-untyped]

from src.application.repository_upgrade.steps.viewpoint_shipped_slug import ViewpointShippedSlugStep
from src.domain.viewpoints.viewpoint_serialization import viewpoint_catalog_to_mapping
from src.domain.viewpoints.viewpoints import ForkLineage, ViewpointCatalog, ViewpointDefinition
from src.infrastructure.repository_upgrade.fs_adapter import FilesystemRepoUpgradeView, FilesystemRepoUpgradeWriter
from src.infrastructure.viewpoint_declarations import load_effective_viewpoint_catalog, shipped_viewpoint_catalog
from tests.support.repository_upgrade_conformance import assert_step_preserves_unknown_content

_SHIPPED = "layered"
_DIAGRAM = "diagram-catalog/diagrams/ARC@1700000000.aaaaaa.applies.puml"
_UNKNOWN = "x-kept-as-written: yes"


def _shipped() -> ViewpointDefinition:
    definition = shipped_viewpoint_catalog().get(_SHIPPED)
    assert definition is not None
    return definition


def _write(root: Path, rel: str, content: str) -> None:
    (root / rel).parent.mkdir(parents=True, exist_ok=True)
    (root / rel).write_text(content, encoding="utf-8")


def _repo(root: Path, *definitions: ViewpointDefinition) -> Path:
    mapping = viewpoint_catalog_to_mapping(ViewpointCatalog(definitions))
    _write(root, ".arch-repo/viewpoints.yaml", str(yaml.safe_dump(mapping, sort_keys=False)))
    return root


def _local_slugs(root: Path) -> list[str]:
    loaded: Any = yaml.safe_load((root / ".arch-repo/viewpoints.yaml").read_text(encoding="utf-8"))
    return [entry["slug"] for entry in loaded["viewpoints"]]


def _apply(root: Path) -> list[str]:
    view, step = FilesystemRepoUpgradeView(root), ViewpointShippedSlugStep()
    findings = step.detect(view)
    step.apply(view, FilesystemRepoUpgradeWriter(root), findings)
    return [finding.finding_id for finding in findings]


def test_a_repository_defining_a_shipped_slug_cannot_load_its_catalogue(tmp_path: Path) -> None:
    root = _repo(tmp_path, replace(_shipped(), name="Our own layers"))

    with pytest.raises(ValueError, match=f"Duplicate viewpoint slug '{_SHIPPED}'"):
        load_effective_viewpoint_catalog([root])


def test_a_copy_of_the_shipped_definition_is_removed(tmp_path: Path) -> None:
    own = ViewpointDefinition(slug="own", version=1, name="Own")
    root = _repo(tmp_path, _shipped(), own)

    assert _apply(root) == [f"shipped-viewpoint-slug:{_SHIPPED}"]

    assert _local_slugs(root) == ["own"]
    assert load_effective_viewpoint_catalog([root]).get(_SHIPPED) == _shipped()


def test_a_different_definition_keeps_its_content_under_a_free_local_slug(tmp_path: Path) -> None:
    ours = replace(_shipped(), name="Our own layers", version=7)
    taken = ViewpointDefinition(slug=f"{_SHIPPED}-local", version=1, name="Already here")
    fork = ViewpointDefinition(
        slug="fork-of-ours", version=1, name="Fork",
        forked_from=ForkLineage(slug=_SHIPPED, version=7, definition_digest="sha256:x"),
    )
    root = _repo(tmp_path, ours, taken, fork)

    assert _apply(root) == [f"shipped-viewpoint-slug:{_SHIPPED}"]

    catalog = load_effective_viewpoint_catalog([root])
    moved = catalog.get(f"{_SHIPPED}-local-2")
    assert moved is not None and (moved.name, moved.version) == ("Our own layers", 7)
    assert catalog.get(_SHIPPED) == _shipped()
    respelled_fork = catalog.get("fork-of-ours")
    assert respelled_fork is not None and respelled_fork.forked_from is not None
    assert respelled_fork.forked_from.slug == f"{_SHIPPED}-local-2"


def test_what_named_the_local_definition_follows_it(tmp_path: Path) -> None:
    root = _repo(tmp_path, replace(_shipped(), name="Our own layers"))
    _write(root, ".arch-repo/viewpoint-pins.yaml", f"- {_SHIPPED}\n- other\n")
    _write(
        root, _DIAGRAM,
        "---\nartifact-id: ARC@1700000000.aaaaaa.applies\nartifact-type: diagram\nname: Applies\n"
        f"viewpoint:\n  slug: {_SHIPPED}\n  version: 2\n{_UNKNOWN}\n---\n@startuml\n@enduml\n",
    )

    _apply(root)

    assert yaml.safe_load((root / ".arch-repo/viewpoint-pins.yaml").read_text()) == [f"{_SHIPPED}-local", "other"]
    diagram = (root / _DIAGRAM).read_text()
    assert f"viewpoint:\n  slug: {_SHIPPED}-local\n  version: 2\n{_UNKNOWN}\n" in diagram


def test_the_rewrite_keeps_what_it_has_no_opinion_about(tmp_path: Path) -> None:
    root = _repo(tmp_path, replace(_shipped(), name="Our own layers"))
    _write(
        root, _DIAGRAM,
        "---\nartifact-id: ARC@1700000000.aaaaaa.applies\nartifact-type: diagram\nname: Applies\n"
        f"viewpoint:\n  slug: {_SHIPPED}\n  version: 2\n{_UNKNOWN}\n---\n@startuml\n@enduml\n",
    )

    assert_step_preserves_unknown_content(
        ViewpointShippedSlugStep(), FilesystemRepoUpgradeView(root), FilesystemRepoUpgradeWriter(root),
        location=_DIAGRAM, unknown_marker=_UNKNOWN,
    )


def test_a_repository_using_no_shipped_slug_has_nothing_to_settle(tmp_path: Path) -> None:
    root = _repo(tmp_path, ViewpointDefinition(slug="own", version=1, name="Own"))

    assert ViewpointShippedSlugStep().detect(FilesystemRepoUpgradeView(root)) == []


def test_the_upgrade_runs_where_the_workspace_names_the_repository_it_repairs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The runtime catalogs of a process merge its workspace's repositories, so an upgrade that read them
    failed on the repository it was run to repair: "This repo root could not be evaluated", for the
    duplicate slug the step settles."""
    from src.application.repository_upgrade.evaluate import evaluate_repository
    from src.application.repository_upgrade.registry import DEFAULT_REGISTRY
    from src.infrastructure import app_bootstrap

    root = _repo(tmp_path / "engagement", replace(_shipped(), name="Our own layers"))
    monkeypatch.setattr(app_bootstrap, "resolve_workspace_repo_roots", lambda start=None: (root, tmp_path / "none"))
    app_bootstrap.process_runtime_catalogs.cache_clear()
    try:
        report = evaluate_repository(
            FilesystemRepoUpgradeView(root), registry=DEFAULT_REGISTRY, software_version="0.0.0-test",
        )
    finally:
        app_bootstrap.process_runtime_catalogs.cache_clear()

    assert not report.has_errors
    assert "viewpoint-shipped-slug" in report.unapplied_required_steps
