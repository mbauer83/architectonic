"""A fixture backend that serves accounts, kept up for a browser run and described on one line.

The browser suite for the login page and the token page needs what the default suite's backend is not: a
deployment under `auth.mode: required`, over HTTP, addressed by a host name of its own. This starts one on
a free port over a throwaway workspace, creates its first system administrator the way an operator does
(`arch-identity init-administrator`), prints one line of JSON saying where it is and how to log in, and serves
until its standard input closes or it is told to stop.

    uv run python tools/quality/accounts_backend.py --public-host arch-accounts.test
    {"base_url": "http://127.0.0.1:41873", "public_origin": "http://arch-accounts.test:41873", ...}
"""

from __future__ import annotations

import argparse
import json
import os
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.quality.at_a_fixed_instant import at_the_instant  # noqa: E402
from tools.quality.fixture_backend import FixtureBackend, fixture_backend  # noqa: E402
from tools.quality.fixture_workspace import ENGAGEMENT, assurance_child_env  # noqa: E402

ADMINISTRATOR_LOGIN = "admin"
#: Not a secret: the deployment it opens is this run's own and is deleted with it.
ADMINISTRATOR_PASSWORD = "seven grey herons at dawn"


def _create_administrator(backend: FixtureBackend, fixed_instant: str | None) -> None:
    password = backend.workspace.root / "secrets" / "administrator-password"
    password.write_text(ADMINISTRATOR_PASSWORD, encoding="utf-8")
    created = subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", *at_the_instant(fixed_instant), "src.infrastructure.cli.arch_identity",
         "init-administrator", "--login", ADMINISTRATOR_LOGIN, "--password-file", str(password)],
        env=backend.env, capture_output=True, text=True, timeout=120, check=False, cwd=str(REPO_ROOT),
    )
    if created.returncode != 0:
        raise RuntimeError(f"arch-identity init-administrator failed:\n{created.stderr}")


def pin_this_process(root: Path) -> None:
    """Point this process's own assurance seams inside `root`, as its children's already are.

    The launcher builds the fixture in-process, through the product's own write tools, and those reach
    the module registry, which probes the default assurance store and the credential store. Only the
    children were handed `fixture_child_env`, so without this the launcher itself looked at the
    developer's real `~/.config/arch-assurance`. Called before anything builds the registry; the same
    definition as the children's, so parent and children name one store."""
    os.environ.update(assurance_child_env(root))


def _pinned(root: Path) -> Path:
    pin_this_process(root)
    return root


def _stop(_signal: int, _frame: object) -> None:
    raise SystemExit(0)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--public-host", default=None, help="the host name browsers address it by")
    parser.add_argument("--second-engagement", default=None, metavar="NAME",
                        help="also serve a second, small engagement under this name")
    parser.add_argument("--fixed-instant", default=None, metavar="YYYY-MM-DDTHH:MM:SSZ",
                        help="pin the deployment's clock to this instant, for figures that show when things were made")
    args = parser.parse_args(argv)

    signal.signal(signal.SIGTERM, _stop)
    with tempfile.TemporaryDirectory(prefix="arch-fixture-") as directory, fixture_backend(
        _pinned(Path(directory)), serving_accounts=True, public_host=args.public_host,
        second_engagement=args.second_engagement, fixed_instant=args.fixed_instant,
    ) as backend:
        _create_administrator(backend, args.fixed_instant)
        public_origin = f"http://{args.public_host}:{backend.port}" if args.public_host else backend.base_url
        print(json.dumps({
            "base_url": backend.base_url, "public_origin": public_origin, "port": backend.port,
            "login": ADMINISTRATOR_LOGIN, "password": ADMINISTRATOR_PASSWORD,
            "engagements": [ENGAGEMENT, *([args.second_engagement] if args.second_engagement else [])],
        }), flush=True)
        # Until whoever started this closes the pipe: a run that dies takes the backend with it.
        sys.stdin.read()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
