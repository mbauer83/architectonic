"""On a server the assurance key is opened with a master password from a mounted file, never the
environment (7.2, D.2).

* A process started with only `ARCH_ASSURANCE_MASTER_PASSWORD_FILE` stores and reads back the key, and
  the password is nowhere in its environment.
* Where the file is named, the inline variable beside it is refused — by the product
  (`test_credential_backend_selection.py`, where backend selection is exercised) and, before the product
  starts, by the container's entrypoint.
* The shipped compose file passes the password as a mounted secret and never inline.

Every vault here is a scratch one under the test's own directory.
"""

from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
_PASSWORD = "a password only the mounted file holds"

_PROBE = """
import os, sys
from src.infrastructure.assurance import _credential_store as cs

cs.set_credential("db-encryption-key", "the key")
cs.reset_backend()
assert cs.get("db-encryption-key") == "the key", "the key reads back through a fresh vault"
assert type(cs._get_backend()).__name__ == "_FernetVault"
environment = open("/proc/self/environ", "rb").read()
sys.stdout.write("leaked" if sys.argv[1].encode() in environment else "clean")
"""


def test_a_process_given_the_password_as_a_file_opens_the_vault_with_no_secret_in_its_environment(
    tmp_path: Path,
) -> None:
    secret = tmp_path / "secrets" / "assurance-master-password"
    secret.parent.mkdir()
    secret.write_text(_PASSWORD + "\n", encoding="utf-8")
    secret.chmod(0o600)
    environment = {
        "PATH": os.environ.get("PATH", ""),
        "HOME": str(tmp_path / "home"),
        # The vault lives in the test's directory, whatever the probe does.
        "ARCH_ASSURANCE_CREDENTIALS_DIR": str(tmp_path / "credentials"),
        "ARCH_ASSURANCE_MASTER_PASSWORD_FILE": str(secret),
    }

    probe = subprocess.run(
        [sys.executable, "-c", _PROBE, _PASSWORD], cwd=ROOT, env=environment,
        capture_output=True, text=True, timeout=120, check=False,
    )

    assert probe.returncode == 0, probe.stderr
    assert probe.stdout == "clean"
    assert (tmp_path / "credentials").exists(), "the vault was written where the test put it"


class TestTheContainer:
    def test_its_entrypoint_refuses_both_forms_before_the_product_starts(self) -> None:
        entrypoint = (ROOT / "docker" / "entrypoint.sh").read_text(encoding="utf-8")
        both = '-n "${ARCH_ASSURANCE_MASTER_PASSWORD_FILE:-}" ] && [ -n "${ARCH_ASSURANCE_MASTER_PASSWORD:-}"'
        refusal = entrypoint.index(both)

        assert "exit 1" in entrypoint[refusal: refusal + 400]
        assert refusal < entrypoint.index("arch-backend"), "refused before the backend starts"

    def test_the_shipped_compose_file_mounts_the_password_and_never_sets_it_inline(self) -> None:
        compose = (ROOT / "docker-compose.yml").read_text(encoding="utf-8")

        assert ":/run/secrets:ro" in compose
        assert "ARCH_ASSURANCE_MASTER_PASSWORD:" not in compose
        assert "ARCH_ASSURANCE_MASTER_PASSWORD=" not in compose
