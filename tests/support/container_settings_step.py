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


def run_settings_step(settings: Path, document: Mapping[str, Any], stated: Mapping[str, str]) -> dict[str, Any]:
    """Write `document` to `settings`, run the step with the `.env` values `stated` (every other toggle the step
    reads unset, and assurance off), and answer the document it leaves."""
    settings.write_text(yaml.safe_dump(dict(document)), encoding="utf-8")
    env = {name: value for name, value in os.environ.items() if not name.startswith("ARCH_")}
    env = {**env, "ARCH_ASSURANCE_ON": "false", **stated}
    subprocess.run([sys.executable, "-", str(settings)], input=settings_step(), text=True, env=env, check=True)
    return yaml.safe_load(settings.read_text(encoding="utf-8"))
