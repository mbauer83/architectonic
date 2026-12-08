"""Where the built GUI is: the directory `arch-backend` serves the SPA from, and what else the build writes there."""

from __future__ import annotations

from pathlib import Path


def gui_dist() -> Path:
    """`tools/gui/dist` of this checkout: the repository root is four levels up from here."""
    return Path(__file__).resolve().parents[3] / "tools" / "gui" / "dist"
