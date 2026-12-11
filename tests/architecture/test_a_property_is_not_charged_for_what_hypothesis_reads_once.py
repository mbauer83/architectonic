"""A property's first input is not charged for what Hypothesis reads once per process.

The health check on slow generation went red for the change-set generators in three runs, each time
for a different property and each time with one input drawn: the worker's first. The strategy builds
a set in milliseconds; the seconds were spent by Hypothesis collecting the constants of every imported
product module and building its character tables, inside that first draw.
`tests.support.hypothesis_first_input` does that reading before the test starts.

Held here in a process of its own, because the condition is a fresh one: a property that is the first
in its process, with the product imported and an empty Hypothesis storage directory, as a new checkout
has. No health check is suppressed and no setting is changed.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

_REPO = Path(__file__).resolve().parents[2]

_PROBE = """
import importlib
import pkgutil
import sys

from hypothesis import given

import src
from tests.support.change_sets import change_sets
from tests.support.hypothesis_first_input import read_what_hypothesis_reads_once

for module in pkgutil.walk_packages(src.__path__, "src."):
    try:
        importlib.import_module(module.name)
    except Exception:  # an optional extra that is not installed is not what this measures
        pass


@given(change_sets())
def the_first_property_of_a_process(generated):
    assert generated.operations is not None


if "--as-the-suite-runs-it" in sys.argv:
    read_what_hypothesis_reads_once()
the_first_property_of_a_process()
"""


def first_property_run(storage: Path, *arguments: str) -> subprocess.CompletedProcess[str]:
    """A change-set property as the first of a new process, over an empty Hypothesis storage directory."""
    return subprocess.run(
        [sys.executable, "-c", _PROBE, *arguments],
        cwd=_REPO, capture_output=True, text=True, timeout=300,
        env={**os.environ, "HYPOTHESIS_STORAGE_DIRECTORY": str(storage)},
    )


def test_the_first_property_of_a_process_passes_its_health_checks(tmp_path: Path) -> None:
    completed = first_property_run(tmp_path / "hypothesis-storage", "--as-the-suite-runs-it")

    assert completed.returncode == 0, completed.stderr
