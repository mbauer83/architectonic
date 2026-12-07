"""The figures of a deployment with accounts are shot at one instant, and only a fixture can pin it (B176.8).

The run of those figures starts its backend through `tools.quality.at_a_fixed_instant`, which pins the product's
clock in the fixture's own process and then runs the module asked for. Nothing a deployment runs sets the clock.
"""

from __future__ import annotations

import ast
import subprocess
import sys
from pathlib import Path

from tools.quality.at_a_fixed_instant import LAUNCHER, at_the_instant

REPO_ROOT = Path(__file__).resolve().parents[2]
INSTANT = "2026-11-02T09:30:00Z"


def test_a_module_run_through_the_launcher_reads_the_pinned_instant(tmp_path: Path) -> None:
    (tmp_path / "what_time_is_it.py").write_text(
        "from src.domain.clock import epoch_seconds, utc_now_iso\nprint(utc_now_iso(), epoch_seconds())\n",
        encoding="utf-8",
    )

    answer = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", *at_the_instant(INSTANT), "what_time_is_it"],
        cwd=str(REPO_ROOT), env={"PYTHONPATH": f"{REPO_ROOT}:{tmp_path}"},
        capture_output=True, text=True, timeout=60, check=True,
    )

    assert answer.stdout.split() == [INSTANT, "1793611800"]


def test_the_real_clock_is_run_without_the_launcher() -> None:
    assert at_the_instant(None) == []
    assert at_the_instant(INSTANT) == [LAUNCHER, INSTANT]


def test_nothing_a_deployment_runs_pins_the_clock() -> None:
    """Only the clock itself names its override; a product module that set it would fix every stamp it wrote."""
    setters = sorted(
        str(path.relative_to(REPO_ROOT))
        for path in (REPO_ROOT / "src").rglob("*.py")
        if path.name != "clock.py" and any(
            isinstance(node, ast.alias) and node.name in {"set_now_override", "frozen_now"}
            for node in ast.walk(ast.parse(path.read_text(encoding="utf-8")))
        )
    )

    assert setters == []
