"""The container's settings step — the Python the entrypoint runs over the live settings document — run as
the entrypoint runs it, so a test asserts what an operator's `.env` toggles write and not a copy of the rule.

The step lives in `docker/container-settings.sh` as a `python - "$SETTINGS_PATH" <<'PY'` block; this is the
one reader of that block.
"""

from __future__ import annotations

import os
import re
import subprocess
import sys
from collections.abc import Mapping
from pathlib import Path
from typing import Any

import yaml  # type: ignore[import-untyped]

from tests.support.source_paths import REPO_ROOT

_LIBRARY = (REPO_ROOT / "docker" / "container-settings.sh").read_text(encoding="utf-8")


def settings_step() -> str:
    match = re.search(r"python - \"\$SETTINGS_PATH\" <<'PY'\n(.*?)\nPY\n", _LIBRARY, re.DOTALL)
    assert match is not None, "container-settings.sh has no settings step"
    return match.group(1)


def _stated(stated: Mapping[str, str]) -> dict[str, str]:
    """The environment with `stated` as the only `.env` values, and assurance off."""
    env = {name: value for name, value in os.environ.items() if not name.startswith("ARCH_")}
    return {**env, "ARCH_ASSURANCE_ON": "false", **stated}


def run_settings_step(settings: Path, document: Mapping[str, Any], stated: Mapping[str, str]) -> dict[str, Any]:
    """Write `document` to `settings`, run the step with the `.env` values `stated` (every other toggle the step
    reads unset, and assurance off), and answer the document it leaves."""
    settings.write_text(yaml.safe_dump(dict(document)), encoding="utf-8")
    subprocess.run(
        [sys.executable, "-", str(settings)], input=settings_step(), text=True, env=_stated(stated), check=True,
    )
    return yaml.safe_load(settings.read_text(encoding="utf-8"))


def settings_step_refusal(settings: Path, document: Mapping[str, Any], stated: Mapping[str, str]) -> str:
    """What the step says when it stops the start for `stated`; it must stop."""
    settings.write_text(yaml.safe_dump(dict(document)), encoding="utf-8")
    ran = subprocess.run(
        [sys.executable, "-", str(settings)], input=settings_step(), text=True, env=_stated(stated),
        capture_output=True, check=False,
    )
    assert ran.returncode != 0, "the settings step let the start go on"
    return ran.stderr


def remote_without_auth_flag(stated: Mapping[str, str]) -> str:
    """What the library's `remote_without_auth_flag` gives the backend for the `.env` values `stated`."""
    script = f'. "{REPO_ROOT / "docker" / "container-settings.sh"}"; remote_without_auth_flag'
    ran = subprocess.run(["sh", "-c", script], text=True, env=_stated(stated), capture_output=True, check=True)
    return ran.stdout.strip()
