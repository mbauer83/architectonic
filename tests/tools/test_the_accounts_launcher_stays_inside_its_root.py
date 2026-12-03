"""The accounts launcher's own process names no assurance path outside its fixture root.

Its children were always given `fixture_child_env`. The launcher itself builds the fixture in-process,
through the product's write tools, and those reach the module registry, which probes the default
assurance store and the credential store. Old behaviour: without overrides in the caller's shell, that
probe looked at the developer's real `~/.config/arch-assurance`.

Asked in a child interpreter with a home directory of the test's own, so the pinning is the launcher's
and not the test session's: `tests/conftest.py` already pins this process.
"""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]

_PROBE = """
import json, sys
from pathlib import Path
from tools.quality.accounts_backend import pin_this_process
root = Path(sys.argv[1])
pin_this_process(root)
from src.infrastructure.assurance._credential_store import _config_dir
from src.infrastructure.assurance.capability import capability_for_deployment
from src.infrastructure.backend.backend_state import backend_state_path
from src.infrastructure.deployment.layout import resolve_manifest
manifest = resolve_manifest()
print(json.dumps({
    "credentials": str(_config_dir()),
    "store": str(capability_for_deployment().db_path),
    "manifest store": str(manifest.assurance_db_path.path),
    "settings": str(manifest.settings_document.path),
    "signals": str(manifest.signals_db_path.path),
    "backend state": str(backend_state_path(start=root)),
}))
"""

#: What a caller's shell may hold that would otherwise decide where the launcher looks.
_SEAMS = (
    "ARCH_ASSURANCE_CREDENTIALS_DIR", "ARCH_ASSURANCE_DB_PATH", "ARCH_SETTINGS_PATH", "ARCH_BACKEND_STATE_DIR",
    "ARCH_ASSURANCE_MASTER_PASSWORD", "ARCH_ASSURANCE_FORBID_REAL_CREDENTIAL_BACKEND", "ARCH_SECURITY_SIGNALS_DB_PATH",
)


def test_every_assurance_path_of_the_launchers_own_process_is_inside_its_root(tmp_path: Path) -> None:
    root, home = tmp_path / "fixture", tmp_path / "home"
    root.mkdir()
    home.mkdir()
    env = {key: value for key, value in os.environ.items() if key not in _SEAMS}

    probed = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-c", _PROBE, str(root)],
        env={**env, "HOME": str(home)}, cwd=REPO_ROOT, capture_output=True, text=True, timeout=120, check=False,
    )

    assert probed.returncode == 0, probed.stderr
    paths = json.loads(probed.stdout.strip().splitlines()[-1])
    outside = {what: path for what, path in paths.items() if not Path(path).is_relative_to(root)}
    assert outside == {}
    assert not (home / ".config").exists()
