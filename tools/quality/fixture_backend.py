"""A backend serving the generated fixture workspace, on its own port, for the duration of a walk.

The other half of the write fixture. `fixture_workspace` builds a repository that may be destroyed;
this serves it, so the three write walks can address a *running product* rather than a directory. All
three need exactly this and none of them should own it: the REST register walks HTTP, the MCP walk
speaks JSON-RPC over the same process, and the GUI harness drives the same origin through the real
adapters.

**Its own port, always.** A walk that wrote through `:8000` would be writing into whatever repository
the developer's backend is serving — the live self-model. Port 0 is bound and released to find a free
one, so no walk can collide with a running dev backend.

**One at a time, enforced here.** `arch_backend`'s pre-start guard reads the backend registered for the
*state directory*, and if one is answering it prints "backend already running on port N" and **exits
0**, whatever `--port` says — it does not fail, it silently does not start, and a walk would then talk
to that backend's content believing it had its own. Found the hard way, by a test that opened two.

The state directory is this module's to choose (`ARCH_BACKEND_STATE_DIR`, see `_child_env`), and it
chooses one inside the fixture workspace — so the guard now compares fixture backends with fixture
backends, and the developer's own backend is neither consulted nor overwritten. What keeps it to one is
therefore this module's cross-process lock, the same way `tests/conftest.py` bounds the PlantUML JVM at
its one acquisition point. Worth stating plainly: the write walks **share one fixture backend** rather
than each starting its own, and that is a deliberate bound on a developer machine rather than a
limitation of the product.

**Started as a subprocess, not in-process.** A `TestClient` app would be a different object from the
served one: no uvicorn lifespan, no teardown steps, no real transport. The defects this release found
were all values crossing a boundary, and an in-process app removes the boundary. The cost is a process
to wait for and to stop, which is what the rest of this module is.

Usage:

    with fixture_backend() as backend:
        walk(backend.base_url)          # a real product, serving disposable content
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.domain.clock import frozen_now  # noqa: E402
from tools.quality import fixture_workspace  # noqa: E402
from tools.quality.at_a_fixed_instant import at_the_instant  # noqa: E402
from tools.quality.fixture_workspace import FixtureWorkspace, build_fixture_workspace  # noqa: E402

#: How long to wait for the process to answer. Generous: the first request builds the index, and this
#: runs on developer machines under load rather than on dedicated CI hardware.
STARTUP_TIMEOUT_SECONDS = 90.0
#: How long to let it stop politely before insisting. The shutdown contract's own budget is smaller.
SHUTDOWN_TIMEOUT_SECONDS = 30.0
#: Probed to decide the process is up. A route that reads the model, so a 200 means the index loaded —
#: `/` would answer from the static bundle before the repository was readable.
READY_PATH = "/api/stats"
#: Held for a fixture backend's whole lifetime. In the xdist-shared temp root so every worker — and a
#: walk run by hand alongside the suite — contends for the same one.
_LOCK_PATH = Path(tempfile.gettempdir()) / "arch-fixture-backend.lock"


@dataclass(frozen=True)
class FixtureBackend:
    """A running backend and the workspace it serves."""

    base_url: str
    port: int
    workspace: FixtureWorkspace
    #: Where the process's combined output goes — read it when a walk fails for reasons it cannot see.
    log: Path
    #: The environment the process runs in — what a command acting on the same deployment must carry
    #: (`arch-identity`, to create the first owner of a backend that serves accounts).
    env: dict[str, str]


def _free_port() -> int:
    """Bind port 0, read what the kernel gave, release it.

    Racy in principle — something could take the port between release and bind — and correct in
    practice for a developer machine. The alternative, a fixed port, is *reliably* wrong: it collides
    with the dev backend this exists to stay away from.
    """
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def _await_ready(
    base_url: str, process: subprocess.Popen[bytes], log: Path, deadline: float, *, serving_accounts: bool = False,
) -> None:
    """Wait for the process to serve, or say why it never will.

    Checks liveness each round, so a process that died during startup reports *that* rather than
    timing out — a 90-second wait on a process that exited two seconds in is the slowest possible way
    to learn nothing.
    """
    last_error = "no attempt made"
    while time.monotonic() < deadline:
        if (code := process.poll()) is not None:
            raise RuntimeError(
                f"fixture backend exited with {code} before serving:\n"
                f"{log.read_text(encoding='utf-8', errors='replace')[-4000:]}"
            )
        try:
            with urllib.request.urlopen(f"{base_url}{READY_PATH}", timeout=5) as response:
                if response.status == 200:
                    return
                last_error = f"HTTP {response.status}"
        except urllib.error.HTTPError as refused:
            # A backend that serves accounts refuses the probe, which carries no credential. It only
            # answers at all once the repository is initialised, so the refusal is the readiness signal.
            with refused:
                if serving_accounts and refused.code == 401:
                    return
                last_error = f"HTTP {refused.code}"
        except (urllib.error.URLError, OSError, TimeoutError) as exc:
            last_error = str(exc)
        time.sleep(0.5)
    raise RuntimeError(
        f"fixture backend did not answer {READY_PATH} in {STARTUP_TIMEOUT_SECONDS}s: {last_error}\n"
        f"{log.read_text(encoding='utf-8', errors='replace')[-4000:]}"
    )


def _stop(process: subprocess.Popen[bytes]) -> None:
    """Ask, then insist.

    `terminate` rather than `arch-backend --stop`: that command finds the backend registered for the
    *workspace*, which is the developer's, not this one. SIGTERM is what the shutdown contract listens
    for, so the teardown steps — including the artifact index close — run the way they do in
    production.
    """
    if process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=SHUTDOWN_TIMEOUT_SECONDS)
    except subprocess.TimeoutExpired:
        process.kill()
        process.wait(timeout=10)


def state_dir_for(workspace: FixtureWorkspace) -> Path:
    """Where the fixture backend registers itself. Inside its own workspace, never the developer's.

    Delegates, because the store builder resolves the same directory for the same reason and the two
    must agree — see `fixture_workspace.state_dir`.
    """
    return fixture_workspace.state_dir(workspace.root)


def _child_env(workspace: FixtureWorkspace) -> dict[str, str]:
    """The environment that keeps the child inside the workspace it is meant to serve.

    Three variables, and each one is a mistake this module exists to make impossible.

    ``ARCH_REPO_ROOT`` / ``ARCH_ENTERPRISE_ROOT``: without them the child inherits the developer's
    roots and serves the live model whatever the flags say.

    ``ARCH_BACKEND_STATE_DIR``: without it the child resolves its state directory from *cwd*, which is
    the repository root — so it read, wrote and deleted the developer's `.arch/backend.pid`.
    Two consequences, and the first hid the second. A dev backend registered there made
    `_guard_prestart` find it, print "backend already running on port 8000" and **exit 0**, so the whole
    write-walk suite failed whenever a developer had a backend up — which is the state running the
    browser suite requires. And with no dev backend, the guard passed and the child *overwrote* that
    file with its own pid and port for the length of the walk, then deleted it on the way out.

    The seam was already there: `backend_state.backend_state_dir` checks this variable before anything else.

    The assurance seams — settings document, store path, credential directory, master password, and the
    state directory above — come from `fixture_workspace.assurance_child_env`, which is also what the
    `arch-assurance` children that *build* the store carry. Restating any of them here is how the
    server ends up unable to open a store the builder created: the credential directory is hashed into
    nothing, but the activation gate the builder writes is only found again if both sides name the same
    vault, and a second spelling fails closed and silently.
    """
    return fixture_workspace.assurance_child_env(workspace.root, {
        **os.environ,
        "ARCH_REPO_ROOT": str(workspace.engagement_root),
        "ARCH_ENTERPRISE_ROOT": str(workspace.enterprise_root),
    })


#: What a run that drives this deployment may ask before sign-in, from its one loopback address.
#:
#: The defaults (`limits.address_sign_ins_per_minute` 60, `limits.sign_ins_per_minute` 180) are sized for
#: people, each of whom signs in a few times a minute at most. A test run is one address that signs in
#: for nearly every test: the accounts browser suite made 47 sign-ins and dozens of anonymous reads of
#: `/api/access/me` in under a minute, so its 61st such request was refused with 429, and which test that
#: fell on depended on the run's pace. The limits themselves are asked by
#: `test_what_is_asked_before_sign_in_is_limited.py`; here they are put out of the way, as
#: `access_fixtures.out_of_the_way_of_the_limits` does for an in-process application.
_LIMITS_FOR_A_TEST_DRIVER = {"address_sign_ins_per_minute": 10_000, "sign_ins_per_minute": 10_000}


def _serve_accounts(
    workspace: FixtureWorkspace, base_url: str, env: dict[str, str], public_host: str | None = None,
) -> dict[str, str]:
    """Turn the fixture into a deployment that serves accounts, and return the environment for it.

    The settings document the fixture wrote gains an `auth:` section naming this backend's own address as
    the public origin, and a `limits:` section a test driver does not run into; the identity store, the
    journal and the pepper file all live inside the fixture root, so nothing of the developer's is read or
    written.
    """
    import yaml

    from src.domain.yaml_documents import parse_yaml

    settings = fixture_workspace.assurance_settings_document(workspace.root)
    document: dict[str, object] = dict(parse_yaml(settings.read_text(encoding="utf-8")) or {})
    # Under a host name of its own the deployment is addressed the way an intranet one is: over HTTP
    # and outside the browser's secure context, which `127.0.0.1` is not.
    port = base_url.rsplit(":", 1)[1]
    public_origin = f"http://{public_host}:{port}" if public_host else base_url
    document["auth"] = {
        "mode": "required", "transport": "http", "public_origin": public_origin,
        "identity_store": str(workspace.root / "identity"),
        "revocation_journal": str(workspace.root / "identity-journal"),
    }
    document["limits"] = _LIMITS_FOR_A_TEST_DRIVER
    rewritten = yaml.safe_dump(document)
    if not isinstance(rewritten, str):
        raise RuntimeError(f"fixture: yaml.safe_dump produced {type(rewritten).__name__}, not a document")
    settings.write_text(rewritten, encoding="utf-8")
    pepper = workspace.root / "secrets" / "identity-pepper"
    pepper.parent.mkdir(parents=True, exist_ok=True)
    pepper.write_text("fixture-pepper-" + "0" * 40, encoding="utf-8")
    served = {**env, "ARCH_IDENTITY_PEPPER_FILE": str(pepper)}
    return {**served, "ARCH_ALLOWED_HOSTS": f"{public_host}:*"} if public_host else served


@contextlib.contextmanager
def fixture_backend(
    root: Path | None = None, *, admin_mode: bool = False, serving_accounts: bool = False,
    public_host: str | None = None, grow: Callable[[FixtureWorkspace], None] | None = None,
    second_engagement: str | None = None, fixed_instant: str | None = None,
) -> Iterator[FixtureBackend]:
    """Build a fixture workspace, serve it on a free port, and stop the process on the way out.

    `root=None` uses a temporary directory removed afterwards, which is the normal case: the content
    is disposable by design and a walk that leaves a repository behind will have someone point a
    backend at it by accident. Pass a path to keep the workspace for inspection after a failure.

    `admin_mode=True` adds `--admin-mode`, which opens `/admin/api/*` — the enterprise write surface.
    `serving_accounts=True` configures `auth.mode: required` for the fixture: every request then needs a
    session or a token, and the first owner is created with `arch-identity` under `backend.env`.
    `public_host` makes that deployment's public origin `http://<public_host>:<port>` and admits the name.

    It is process-wide: one backend cannot be both, and `_require_admin` answers 403 rather than
    pretending. So the admin operations need a **second, sequential** run rather than more steps in the
    first one, and the cross-process lock is what makes "sequential" true rather than hoped for.

    `second_engagement` names a further engagement to serve beside the fixture's own, at
    `/e/<name>/`: a small repository of its own, declared with the first in an `arch-workspace.yaml` the
    backend is started beside, since `--engagement` names what a workspace declares.

    `fixed_instant`, a `YYYY-MM-DDTHH:MM:SSZ` stamp, pins the clock of the content built and of the backend
    to that instant (`at_a_fixed_instant`), for the documentation's figures, which show when things were made.

    `grow`, where given, adds content to the built workspace before the backend starts serving it
    (`fixture_growth.grow_fixture_workspace`, for the response-budget gate's grown fixture).
    """
    with contextlib.ExitStack() as stack:
        # Taken before the workspace is built, so a waiting walk does not generate content it then
        # cannot serve. Blocking rather than failing: a second walk should queue, not lose its turn.
        guard = stack.enter_context(_LOCK_PATH.open("w"))
        fcntl.flock(guard, fcntl.LOCK_EX)
        stack.callback(fcntl.flock, guard, fcntl.LOCK_UN)

        if root is None:
            root = Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="arch-fixture-")))
        if fixed_instant is None:
            workspace = build_fixture_workspace(root)
        else:
            with frozen_now(fixed_instant):
                workspace = build_fixture_workspace(root)
        if grow is not None:
            grow(workspace)
        port = _free_port()
        base_url = f"http://127.0.0.1:{port}"

        # A file rather than a pipe. A `PIPE` nobody drains can fill and block the child, and its
        # reader has to be closed by hand — I left that out first time round and it surfaced as
        # `ResourceWarning: unclosed file`, which is the same leak the artifact index had.
        log = Path(stack.enter_context(tempfile.NamedTemporaryFile(
            prefix="arch-fixture-backend-", suffix=".log", delete=True,
        )).name)
        sink = stack.enter_context(log.open("wb"))

        env = _child_env(workspace)
        if serving_accounts:
            env = _serve_accounts(workspace, base_url, env, public_host)

        also: list[str] = []
        started_in = REPO_ROOT
        if second_engagement is not None:
            fixture_workspace.declare_second_engagement(workspace, second_engagement)
            also = ["--engagement", second_engagement]
            # Beside the workspace file that declares both; the code is found through the path instead.
            started_in = workspace.root
            env = {**env, "PYTHONPATH": os.pathsep.join(filter(None, [str(REPO_ROOT), env.get("PYTHONPATH")]))}

        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable,
                "-m",
                *at_the_instant(fixed_instant),
                "src.infrastructure.backend.arch_backend",
                "--repo-root",
                str(workspace.engagement_root),
                "--enterprise-root",
                str(workspace.enterprise_root),
                "--host",
                "127.0.0.1",
                "--port",
                str(port),
                *(["--admin-mode"] if admin_mode else []),
                *also,
            ],
            cwd=str(started_in),
            stdout=sink,
            stderr=subprocess.STDOUT,
            env=env,
        )
        stack.callback(_stop, process)
        _await_ready(
            base_url, process, log, time.monotonic() + STARTUP_TIMEOUT_SECONDS, serving_accounts=serving_accounts,
        )
        yield FixtureBackend(base_url=base_url, port=port, workspace=workspace, log=log, env=env)


def main(argv: list[str] | None = None) -> int:
    """Serve a fixture workspace until interrupted — for driving a walk by hand."""
    import argparse

    parser = argparse.ArgumentParser(description=main.__doc__)
    parser.add_argument("--root", type=Path, default=None, help="keep the workspace here")
    args = parser.parse_args(argv)

    with fixture_backend(args.root) as backend:
        print(f"fixture backend serving {backend.workspace.engagement_root}")
        print(f"  {backend.base_url}")
        print("  Ctrl-C to stop")
        with contextlib.suppress(KeyboardInterrupt):
            while True:
                time.sleep(1)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
