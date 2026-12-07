"""Run a module of the product with its clock pinned to one instant: for a fixture whose pictures must not change.

    python -m tools.quality.at_a_fixed_instant 2026-11-02T09:30:00Z src.infrastructure.backend.arch_backend --port …

The documentation's figures of a deployment with accounts show when things were made, given and stated. Shot
on the real clock, every re-shoot changed them. The product's clock (`src.domain.clock`) has one seam for this,
`set_now_override`, which a deployment never sets; this launcher sets it in a fixture's own process and then runs
the module asked for as `__main__`, so no code path a deployment runs reads a fixed clock.
"""

from __future__ import annotations

import runpy
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.domain.clock import set_now_override  # noqa: E402

#: This launcher, as `python -m` names it.
LAUNCHER = "tools.quality.at_a_fixed_instant"


def at_the_instant(instant: str | None) -> list[str]:
    """What goes between `python -m` and a module's name to run it at `instant`; nothing for the real clock."""
    return [] if instant is None else [LAUNCHER, instant]


def main(argv: list[str]) -> None:
    """Pin the clock to `argv[0]` (a `YYYY-MM-DDTHH:MM:SSZ` stamp) and run the module `argv[1]` with the rest."""
    if len(argv) < 2:
        raise SystemExit("usage: at_a_fixed_instant <YYYY-MM-DDTHH:MM:SSZ> <module> [argument …]")
    instant, module, *arguments = argv
    set_now_override(instant)
    sys.argv = [module, *arguments]
    runpy.run_module(module, run_name="__main__", alter_sys=True)


if __name__ == "__main__":
    main(sys.argv[1:])
