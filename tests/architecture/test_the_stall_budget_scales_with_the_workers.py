"""The budget after which a test run is treated as stuck scales with the number of workers that share the work.

It was a fixed twenty minutes, set when the suite took four and a half on twenty workers. At six workers the
first half alone takes about seventeen minutes on a developer box, and under memory pressure it crossed the
budget and was killed mid-run, reading as a hang. A run on fewer workers is slower, not stuck. [B225]
"""

from __future__ import annotations

from types import SimpleNamespace

import pytest

from tests.support.stall_budget import (
    FLOOR_SECONDS,
    MARGIN,
    SUITE_WORK_SECONDS,
    stuck_after_seconds,
    workers_of,
)


def test_fewer_workers_get_a_longer_budget() -> None:
    assert stuck_after_seconds(6) > stuck_after_seconds(8) > stuck_after_seconds(20)


def test_the_budget_is_the_margin_over_the_suites_work_shared_by_the_workers() -> None:
    assert stuck_after_seconds(6) == MARGIN * SUITE_WORK_SECONDS // 6


def test_six_workers_have_room_for_a_whole_suite_as_measured() -> None:
    """At `-n 6` on 16 GB the two halves took 1,003 s and 397 s (2026-12-03): the whole suite in one run is
    1,400 s, more than the old twenty minutes."""
    assert stuck_after_seconds(6) >= 2 * 1_400


def test_many_workers_never_get_less_than_the_floor() -> None:
    assert stuck_after_seconds(64) == FLOOR_SECONDS


@pytest.mark.parametrize("numprocesses", [None, 0])
def test_a_run_without_workers_is_one_worker(numprocesses: int | None) -> None:
    config = SimpleNamespace(option=SimpleNamespace(numprocesses=numprocesses))
    assert workers_of(config) == 1
    assert stuck_after_seconds(workers_of(config)) == MARGIN * SUITE_WORK_SECONDS


def test_the_worker_count_is_read_from_the_resolved_option() -> None:
    assert workers_of(SimpleNamespace(option=SimpleNamespace(numprocesses=6))) == 6
    assert workers_of(SimpleNamespace(option=SimpleNamespace())) == 1


def test_the_session_is_armed_with_the_derived_budget(monkeypatch: pytest.MonkeyPatch) -> None:
    """The controller arms `faulthandler` with the derivation for its own worker count."""
    from tests import conftest

    armed: list[float] = []
    monkeypatch.setattr(conftest.faulthandler, "dump_traceback_later", lambda seconds, **_: armed.append(seconds))
    controller = SimpleNamespace(option=SimpleNamespace(numprocesses=6), add_cleanup=lambda _: None)

    conftest.pytest_configure(controller)  # type: ignore[arg-type]

    assert armed == [stuck_after_seconds(6)]
