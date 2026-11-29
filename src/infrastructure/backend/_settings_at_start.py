"""What `arch-backend` does about a settings document that states what nothing reads."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Callable

from src.config.settings import load_settings
from src.config.unknown_settings import SettingsInvalid, tolerating_what_nothing_reads


def under_readable_settings(parser: argparse.ArgumentParser, run: Callable[[], None], *, inspecting: bool) -> None:
    """Run the command, having read the settings document first.

    Before anything is decided by a setting, a document that states what nothing reads is said so, by
    name, and not acted on with a default in its place: starting is refused as a usage error.

    A backend that is running is looked at and stopped (`inspecting`) whatever was written into the
    document since it started. Those commands read the log level and the port; they say what is wrong
    and go on with the defaults for them.
    """
    try:
        load_settings()
    except SettingsInvalid as exc:
        if not inspecting:
            parser.error(str(exc))
        print(f"arch-backend: {exc} Going on with the defaults for what this command reads.", file=sys.stderr)
        with tolerating_what_nothing_reads():
            run()
        return
    run()
