"""The composition-root closure for the ``viewpoint_execution`` strategy resolves a real
catalog, registries and read access against a fixture repo on disk, registered exactly as
``app_bootstrap.py`` wires it — over the roots the refresh is querying, whatever roots the
derivation's stored parameters name."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.derivation.strategy_registry import DerivationStrategyCatalogBuilder
from src.application.derivation.viewpoint_execution import SPEC
from src.domain.viewpoints.view_derivations import SourceModelSnapshot
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.derivation_strategy_wiring import viewpoint_execution_derive


def _entity_md(artifact_id: str, name: str) -> str:
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: application-component
name: "{name}"
version: 0.1.0
status: active
last-updated: '2026-01-01'
---

<!-- §content -->

## {name}

Entity for derivation-strategy-wiring testing.

## Properties

| Attribute | Value |
|---|---|

<!-- §display -->

### archimate

```yaml
domain: Application
element-type: Application Component
label: "{name}"
alias: AC_{artifact_id.split(".")[-1].replace("-", "_")}
```
"""


def _derive(tmp_path: Path, parameters: dict[str, object]) -> tuple[str, frozenset[str]]:
    root = tmp_path / "engagements" / "ENG-DSW" / "architecture-repository"
    entity_id = "ARC@1000000000.EntDsw.wiring-entity"
    path = root / "model" / "application" / "application-component" / f"{entity_id}.md"
    path.parent.mkdir(parents=True)
    path.write_text(_entity_md(entity_id, "Wiring Entity"), encoding="utf-8")

    builder = DerivationStrategyCatalogBuilder()
    builder.register(SPEC, viewpoint_execution_derive)
    catalog = builder.build()

    derive_fn = catalog.lookup_derive_fn(SPEC.name, SPEC.version)
    assert derive_fn is not None

    candidates = derive_fn(parameters, SourceModelSnapshot(repo_scope="both"), shared_artifact_index([root]))
    return entity_id, frozenset(candidates.entity_ids)


def test_viewpoint_execution_derive_reads_the_roots_the_refresh_is_querying(tmp_path: Path) -> None:
    entity_id, derived = _derive(tmp_path, {"query": {}})

    assert entity_id in derived


def test_roots_stated_in_the_parameters_are_never_read(tmp_path: Path) -> None:
    """A diagram authored elsewhere stored that machine's path. Read from it, the refresh derived
    from a directory that is not there and proposed removing everything the view holds."""
    elsewhere = tmp_path / "another-machine" / "architecture-repository"

    entity_id, derived = _derive(tmp_path, {"query": {}, "repo_roots": [str(elsewhere)]})

    assert entity_id in derived


def test_a_query_that_cannot_say_what_it_reads_is_refused_whatever_the_parameters_state(tmp_path: Path) -> None:
    """The parameters were the fallback for such a query; nothing passes one, so there is none."""
    with pytest.raises(TypeError, match="states its repository roots"):
        viewpoint_execution_derive(
            {"query": {}, "repo_roots": [str(tmp_path)]}, SourceModelSnapshot(repo_scope="both"), object(),  # type: ignore[arg-type]
        )
