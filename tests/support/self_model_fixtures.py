"""The self-model as fixtures: copied once per worker, copied again for each test that writes.

Registered for the whole suite through `pytest_plugins` in `tests/conftest.py`. The imports are
deferred so loading the plugin costs nothing for the tests that never ask for the model.
"""

from __future__ import annotations

from pathlib import Path

import pytest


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
