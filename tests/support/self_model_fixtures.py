"""The self-model as fixtures: copied once per worker, copied again for each test that writes.

Beside it, the same copy with the awkward shapes of `tests.support.awkward_shapes` built onto it, and
a scratch assurance store seeded from the self-model's own seed with two analyses sharing a node.

Registered for the whole suite through `pytest_plugins` in `tests/conftest.py`. The imports are
deferred so loading the plugin costs nothing for the tests that never ask for the model.
"""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

import pytest

if TYPE_CHECKING:
    from tests.support.awkward_shapes import AwkwardShapes, SharedAnalyses


@dataclass(frozen=True)
class AwkwardModel:
    """A copy of the self-model with the awkward shapes on it, and what was built."""

    repo: Path
    shapes: AwkwardShapes


@pytest.fixture(scope="session")
def self_model_original(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """A copy of the self-model, made once per worker. Nothing may write to it: take `self_model`."""
    from tests.support.authoring_flows import SELF_MODEL, copy_repository  # noqa: PLC0415

    return copy_repository(SELF_MODEL, tmp_path_factory.mktemp("self-model"))


@pytest.fixture
def self_model(self_model_original: Path, tmp_path: Path) -> Path:
    """A copy of the self-model of this test's own, to write to as it likes."""
    from tests.support.authoring_flows import copy_repository  # noqa: PLC0415

    return copy_repository(self_model_original, tmp_path)


@pytest.fixture(scope="session")
def awkward_model_original(self_model_original: Path, tmp_path_factory: pytest.TempPathFactory) -> AwkwardModel:
    """A copy of the self-model with every awkward shape built onto it, once per worker. Read-only."""
    from tests.support.authoring_flows import copy_repository  # noqa: PLC0415
    from tests.support.awkward_shapes import build_awkward_shapes  # noqa: PLC0415
    from tests.support.rendered_pictures import plantuml_available  # noqa: PLC0415

    repo = copy_repository(self_model_original, tmp_path_factory.mktemp("awkward-model"))
    return AwkwardModel(repo, build_awkward_shapes(repo, drawable=plantuml_available()))


@pytest.fixture
def awkward_model(awkward_model_original: AwkwardModel, tmp_path: Path) -> AwkwardModel:
    """A copy of the awkward model of this test's own, to write to as it likes."""
    from tests.support.authoring_flows import copy_repository  # noqa: PLC0415

    return AwkwardModel(copy_repository(awkward_model_original.repo, tmp_path), awkward_model_original.shapes)


@pytest.fixture
def shared_analyses(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Iterator[SharedAnalyses]:
    """The self-model's assurance seed in a scratch store every assurance tool of this process serves,
    with two analyses that share a node. Skipped where the store's cipher is not installed."""
    from tests.support.assurance_store_template import serving_the_store_at  # noqa: PLC0415
    from tests.support.authoring_flows import SELF_MODEL  # noqa: PLC0415
    from tests.support.awkward_shapes import analyses_sharing_nodes, drawn_pair  # noqa: PLC0415

    with serving_the_store_at(tmp_path / "assurance" / "store.db", monkeypatch) as store:
        seed = SELF_MODEL / ".arch-repo" / "assurance-seed.json"
        yield analyses_sharing_nodes(store, seed, drawn_pair(SELF_MODEL)[0])
