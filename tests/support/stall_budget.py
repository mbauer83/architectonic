"""How long a test run may take before it is treated as stuck: scaled by the workers that share the work.

The suite is a fixed amount of work, and the workers divide it. Measured at `-n 6` on a 16 GB developer box
(2026-12-03), the two halves took 1,003 s and 397 s: 1,400 s of wall time over six workers, about 8,400
worker-seconds. Spread over *n* workers that is 8,400 / n seconds, and the budget is twice that, because the
same machine under memory pressure has run that slow without anything being stuck. Many workers never get
less than twenty minutes, the fixed budget this replaces, which was set at twenty workers and is still more
than enough there.

The budget is a ceiling over the whole suite. A run of a few files finishes far inside it, which costs
nothing: it only ever decides how long a genuinely hung run waits before it is stopped.
"""

from __future__ import annotations

from typing import Any

#: The whole suite's work in worker-seconds: 1,400 s of wall time at six workers, measured 2026-12-03.
SUITE_WORK_SECONDS = 1_400 * 6
#: How much slower than measured a run may be before it is treated as stuck.
MARGIN = 2
#: The least budget any run gets: the fixed twenty minutes this derivation replaced.
FLOOR_SECONDS = 20 * 60


def workers_of(config: Any) -> int:
    """The workers a session shares the suite among: xdist's resolved `numprocesses` (`auto` is resolved to a
    number before `pytest_configure`), and one where the run has no workers (`-n 0`, or no xdist)."""
    return max(1, getattr(config.option, "numprocesses", None) or 1)


def stuck_after_seconds(workers: int) -> int:
    """Seconds after which a session on *workers* workers is treated as stuck."""
    return max(FLOOR_SECONDS, MARGIN * SUITE_WORK_SECONDS // max(1, workers))
