"""Unified FastAPI + MCP backend entry point."""

from __future__ import annotations

import argparse
import logging
import os
import signal
import sys
from collections.abc import Callable
from pathlib import Path
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.application.artifacts.query import ArtifactRepository
    from src.infrastructure.identity.runtime import AccessRuntime

import uvicorn

from src.application.access.system_work import as_the_system
from src.config.auth_settings import AuthSettingsInvalid, auth_settings
from src.config.settings import backend_allows_remote_without_auth, backend_min_log_level
from src.infrastructure.backend import _lifecycle_cli, backend_control, server_roots
from src.infrastructure.backend._access_startup import open_configured_access
from src.infrastructure.backend._lifecycle_cli import (
    _run_status,
    _run_stop,
    _stop_for_restart,
)
from src.infrastructure.backend._not_servable import RepositoryNotServable
from src.infrastructure.backend._settings_at_start import under_readable_settings
from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.backend.backend_probe import (
    await_backend_startup,
    probe_backend,
    resolve_backend_port,
)
from src.infrastructure.backend.backend_start_lock import backend_start_lock
from src.infrastructure.backend.backend_state import (
    backend_log_path,
    process_exists,
    read_backend_state,
    remove_own_backend_state,
    write_backend_state,
)
from src.infrastructure.backend.bind_policy import REMOTE_OPT_IN_FLAG, bind_refusal, is_loopback
from src.infrastructure.backend.engagement_attachments import attached_engagements_to_serve, opened_at_start
from src.infrastructure.backend.log_rotation import (
    keep_bounded,
    point_output_at,
    policy_from_settings,
)
from src.infrastructure.backend.server_roots import engagements_also_served, served_engagement_name
from src.infrastructure.backend.shutdown import DRAIN_SECONDS, shutdown_signal

logger = logging.getLogger(__name__)


# ── Entry point ───────────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> None:
    from src.infrastructure.git.git_auth import register_token_file

    parser = _build_parser()
    args = parser.parse_args(argv)
    register_token_file(args.git_token_file)
    under_readable_settings(parser, lambda: _started(args, parser, argv), inspecting=bool(args.status or args.stop))


def _started(args: argparse.Namespace, parser: argparse.ArgumentParser, argv: list[str] | None) -> None:
    if not (args.status or args.stop) and _is_background_tty_job():
        log_path = _redirect_stdio_to_backend_log(start=Path.cwd())
        print(f"arch-backend detected a background TTY job; redirecting output to {log_path}")

    log_level = getattr(logging, backend_min_log_level(), logging.INFO)
    logging.basicConfig(
        level=logging.CRITICAL if args.status else log_level,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        force=True,
    )
    resolved_port = resolve_backend_port(start=Path.cwd(), explicit_port=args.port)

    # These pass the port the *command line* named — None unless `--port` was given — because the
    # record, not the preferred port, is what says where this workspace's backend actually is.
    if args.status:
        _run_status(args.port)
        return
    if args.stop:
        _run_stop(args, args.port)
        return
    _refuse_an_unguarded_remote_bind(args, parser)
    if args.daemon:
        # A starter, so under the start lock: a bridge starting this workspace's backend at the same
        # moment would otherwise be judged a wedged backend by the guard below.
        from src.infrastructure.backend.backend_launch import START_LOCK_WAIT_SECONDS  # noqa: PLC0415

        with backend_start_lock(Path.cwd(), timeout_s=START_LOCK_WAIT_SECONDS):
            _start(args, parser, argv, resolved_port)
        return
    # The foreground server takes no lock: a lock holder may be the process that spawned it.
    _start(args, parser, argv, resolved_port)


def _refuse_an_unguarded_remote_bind(args: argparse.Namespace, parser: argparse.ArgumentParser) -> None:
    """Stop before anything starts when the backend would listen beyond the loopback unbidden."""
    opted_in = args.allow_remote_without_auth or backend_allows_remote_without_auth()
    try:
        authenticated = auth_settings().required
    except AuthSettingsInvalid as exc:
        parser.error(str(exc))
    if refusal := bind_refusal(args.host, opted_in=opted_in, authenticated=authenticated):
        parser.error(refusal)
    if not is_loopback(args.host) and not authenticated:
        logger.warning(
            "Listening on %s without authentication, as opted in; the deployment must guard this address",
            args.host,
        )


def _start(
    args: argparse.Namespace, parser: argparse.ArgumentParser, argv: list[str] | None, resolved_port: int
) -> None:
    if args.restart:
        _stop_for_restart(args.port)
    # Two questions, in this order: is this workspace's *own* backend in a state that must be
    # resolved by hand (suspended, wedged), and only then — where may a new one serve.
    if not _guard_prestart(resolved_port, for_daemon=args.daemon, restart=args.restart):
        return
    # Through the module, not by imported name: one seam for a test that stubs the decision, whichever
    # command reaches it (the note in `_lifecycle_cli` records what the name form once cost).
    serving_port = _lifecycle_cli._serving_port(args)
    if serving_port is None:
        return
    if args.daemon:
        _run_daemon(args, serving_port, argv)
        return
    _run_foreground(args, parser, serving_port)


# ── Argument parsing ──────────────────────────────────────────────────────────

def _build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Unified architecture backend")
    p.add_argument("--repo-root", default=None,
                   help="Engagement repository root (default: ARCH_REPO_ROOT or arch-init state)")
    p.add_argument("--enterprise-root", default=None,
                   help="Enterprise repository root (default: ARCH_ENTERPRISE_ROOT or arch-init state)")
    p.add_argument("--engagement", action="append", default=[], metavar="NAME", dest="also_serve",
                   help="Also serve this engagement of the workspace configuration, at /e/NAME/ (repeatable). "
                        "Every engagement is then reached by its own address; none is the default")
    p.add_argument("--admin-mode", action="store_true", default=False,
                   help="Enable enterprise-repo writes through /admin/api/*")
    p.add_argument("--read-only", action="store_true", default=False,
                   help="Block all engagement-repo writes (use for shared/review deployments)")
    p.add_argument("--stop", action="store_true", default=False,
                   help="Stop the currently running arch-backend for this workspace")
    p.add_argument("--status", action="store_true", default=False,
                   help="Show whether arch-backend is running for this workspace")
    p.add_argument("--restart", action="store_true", default=False,
                   help="Stop the running backend before starting a new one")
    p.add_argument("--daemon", action="store_true", default=False,
                   help="Start arch-backend detached with output in .arch/backend.log")
    p.add_argument("--host", default="127.0.0.1",
                   help="Address to listen on. Anything but the loopback needs --allow-remote-without-auth")
    p.add_argument(REMOTE_OPT_IN_FLAG, dest="allow_remote_without_auth", action="store_true", default=False,
                   help="Permit a non-loopback --host. The backend has no authentication: use only behind "
                        "a VPN, firewall or authenticating proxy (setting: backend.allow_remote_without_auth)")
    p.add_argument("--port", type=int, default=None)
    p.add_argument("--git-token-file", default=None, metavar="PATH",
                   help="Read the HTTPS personal access token from this file (alternative to "
                        "ARCH_GIT_HTTPS_TOKEN; keeps the secret out of the environment)")
    return p


# ── Background-TTY utilities ──────────────────────────────────────────────────

def _is_background_tty_job() -> bool:
    try:
        return sys.stderr.isatty() and os.tcgetpgrp(sys.stderr.fileno()) != os.getpgrp()
    except OSError:
        return False


def _redirect_stdio_to_backend_log(*, start: Path | None = None) -> Path:
    """Detach this process's stdio: input from nowhere, output to the log.

    The output half is `log_rotation.point_output_at`, which is also how a rotation re-points the
    same descriptors — one definition of "this process writes to that file", so the two cannot
    disagree about how it is done.
    """
    log_path = backend_log_path(start)
    null_fd = os.open(os.devnull, os.O_RDONLY)
    try:
        os.dup2(null_fd, sys.stdin.fileno())
    finally:
        if null_fd > 2:
            os.close(null_fd)
    point_output_at(log_path)
    return log_path


# ── Pre-start guard (shared by daemon and foreground) ─────────────────────────

def _guard_prestart(resolved_port: int, *, for_daemon: bool, restart: bool) -> bool:
    """Return False if startup should abort (already running); raise SystemExit on fatal conditions."""
    existing = read_backend_state()
    if existing is not None:
        existing_port = existing.get("port")
        if isinstance(existing_port, int) and probe_backend(existing_port):
            print(f"backend already running on port {existing_port}")
            return False

    status = backend_control.backend_status(port=resolved_port)
    if status.get("running"):
        print(f"backend already running on port {status.get('port')} (pid {status.get('pid')})")
        return False
    if status.get("reason") in {"stopped_backend", "unhealthy_backend"}:
        if for_daemon and restart:
            cleanup = backend_control.stop_backend(port=resolved_port)
            if not cleanup.get("stopped") and cleanup.get("reason") not in {"not_running", "stale_pid"}:
                raise SystemExit(
                    f"arch-backend pid {status.get('pid')} is not healthy and could not be stopped; "
                    "run 'arch-backend --stop' manually"
                )
        else:
            suffix = " or 'arch-backend --restart --daemon'" if for_daemon else " or 'arch-backend --restart'"
            raise SystemExit(
                f"arch-backend pid {status.get('pid')} is on port {resolved_port} but is not healthy; "
                f"run 'arch-backend --stop'{suffix}"
            )
    # A port held by somebody else is no longer a reason not to start: this workspace's backend
    # serves its own repositories wherever it can bind, and the endpoint plan has already chosen
    # where. Aborting here is what made a second checkout unable to run at all.
    if status.get("reason") in {"foreign_workspace", "unmanaged_backend", "port_in_use"}:
        logger.info(
            "Port %s is occupied by something that is not this workspace's backend (%s); "
            "the endpoint plan decides where to serve",
            resolved_port,
            status.get("reason"),
        )
    return True


# ── Daemon command ────────────────────────────────────────────────────────────

def _get_git_credentials():  # type: ignore[no-untyped-def]
    from src.infrastructure.backend.backend_launch import workspace_git_credentials
    # Verify up front: a wrong interactively-entered passphrase re-prompts until valid (or Ctrl-C);
    # a wrong environment/non-interactive credential fails loudly instead of starting sync broken.
    return workspace_git_credentials(Path.cwd())


def _run_daemon(args: argparse.Namespace, resolved_port: int, argv: list[str] | None) -> None:
    creds = _get_git_credentials()
    if creds is not None:
        from src.infrastructure.git.git_askpass import credentials_to_env_overrides
        os.environ.update(credentials_to_env_overrides(creds))
    log_path = backend_log_path(Path.cwd())
    pid = _start_daemon(argv=argv, log_path=log_path, port=resolved_port)
    verdict = await_backend_startup(
        lambda: probe_backend(resolved_port),
        lambda: process_exists(pid),
    )
    if verdict == "serving":
        print(f"backend started on port {resolved_port} (pid {pid}); log: {log_path}")
        return
    if verdict == "exited":
        raise SystemExit(f"backend on port {resolved_port} exited during startup; see {log_path}")
    raise SystemExit(
        f"backend on port {resolved_port} is running (pid {pid}) but never answered; see {log_path}"
    )


def _start_daemon(*, argv: list[str] | None, log_path: Path, port: int | None = None) -> int:
    """Re-run this invocation detached, minus the flags that described the launcher's role.

    The child is spawned through `backend_launch.spawn_detached`, the one seam every detached start
    goes through; the credentials it carries were already placed in this process's environment by
    `_run_daemon`, which the child inherits.
    """
    from src.infrastructure.backend.backend_launch import spawn_detached

    return spawn_detached(
        [sys.argv[0], *_daemon_argv(argv, port=port)], workspace=Path.cwd(), log_path=log_path, credentials=None,
    )


def _daemon_argv(argv: list[str] | None, *, port: int | None = None) -> list[str]:
    """The child's arguments: this run's, minus the flags that describe the parent's role.

    The chosen port is passed on explicitly. The child would otherwise plan its endpoint again from
    the same inputs and normally agree — but "normally" is not an invariant, and the parent is the
    process that will report the address to the operator.
    """
    raw = list(sys.argv[1:] if argv is None else argv)
    kept = [arg for arg in raw if arg not in ("--daemon", "--restart", "--stop")]
    if port is None:
        return kept
    return [*_without_port_argument(kept), "--port", str(port)]


def _without_port_argument(argv: list[str]) -> list[str]:
    remaining = list(argv)
    while "--port" in remaining:
        index = remaining.index("--port")
        del remaining[index : index + 2]
    return remaining



class _AnnouncingServer(uvicorn.Server):
    """A uvicorn server that announces the stop as the signal lands, not after the drain.

    This ordering is the whole mechanism, and getting it wrong is invisible. uvicorn waits for open
    connections *before* it runs the lifespan teardown, so announcing from the teardown — as this
    first did — reaches the event streams only after the drain has already given up on them. The log
    said so plainly: `Cancel 3 running task(s), timeout graceful shutdown exceeded`, and only then
    the announcement. The streams were being severed, not ended; `timeout_graceful_shutdown` was
    carrying the whole stop on its own and the signal clause was decorative.

    `handle_exit` is uvicorn's own signal seam, so announcing here puts it before the drain: the
    streams end themselves, the drain completes because the connections *closed*, and the timeout
    goes back to being the backstop it is meant to be.
    """

    def handle_exit(self, sig: int, frame: object) -> None:
        # Which signal, and whether this process still has the parent it was started under. A clean
        # teardown records how the backend stopped and nothing about why; these are the two facts a
        # signal can carry that separate the causes. SIGHUP with no parent is a session that ended
        # under a detached process; SIGTERM is something that asked, and `stop_provenance` says who
        # if it was this project's tooling; SIGINT is an interrupt reaching the process group.
        parent = os.getppid()
        logger.info(
            "Stopping on %s (pid=%s ppid=%s%s)",
            signal.Signals(sig).name if sig in set(signal.Signals) else sig,
            os.getpid(),
            parent,
            ", original parent has exited" if parent == 1 else "",
        )
        shutdown_signal.begin()
        super().handle_exit(sig, frame)  # type: ignore[arg-type]


def server_config(app: "Callable[..., Any]", *, host: str, port: int) -> uvicorn.Config:
    """How uvicorn serves the ASGI app, under the shutdown contract in `backend.shutdown`.

    `timeout_graceful_shutdown` is not optional: uvicorn's default is to wait for open connections
    for ever, and one abandoned event stream is enough to make that never end.

    `access_log=False` because the application already logs every request. Measured: one `curl`
    produced three lines — `HTTP request started` and `HTTP request completed` from the app's own
    middleware, plus uvicorn's access line, which is a second rendering of the same event carrying
    less (no duration). The SPA polls continuously, so the third of the volume this drops is the
    third that said nothing new: `/api/sync/status` alone appeared 7,238 times in one window.

    `proxy_headers=False` because a forwarding header has one reader, `ClientNetworks`, which believes
    it only from the peers `auth.trusted_proxies` names. uvicorn's default reads `X-Forwarded-For`
    itself for a peer on the loopback and replaces the connection's address with what the header
    says before the application sees it, so a loopback peer chose its own address with no proxy
    declared.

    `server_header=False`: a `server: uvicorn` header tells a stranger what serves the deployment and
    nothing a client needs.
    """
    return uvicorn.Config(
        app, host=host, port=port, log_level=backend_min_log_level().lower(),
        timeout_graceful_shutdown=DRAIN_SECONDS, access_log=False, proxy_headers=False, server_header=False,
    )


def _serve(app: "Callable[..., Any]", *, host: str, port: int) -> None:
    _AnnouncingServer(server_config(app, host=host, port=port)).run()


# ── Foreground server ─────────────────────────────────────────────────────────

def _run_foreground(args: argparse.Namespace, parser: argparse.ArgumentParser, resolved_port: int) -> None:
    repo_root_path, enterprise_root_path = server_roots.resolve_server_roots(args.repo_root, args.enterprise_root)
    if repo_root_path is None:
        parser.error(
            "No --repo-root given, ARCH_REPO_ROOT not set, and no .arch/init-state.yaml found. Run arch-init first.")

    access = _open_what_is_served(args, parser, repo_root_path, enterprise_root_path)

    # Started here rather than from the application's lifespan: rotation re-points *this process's*
    # descriptors, which the entry point owns and an app object does not. It is a no-op unless stdout
    # already is the log, so a foreground run on a terminal keeps its console.
    keep_bounded(backend_log_path(Path.cwd()), policy_from_settings())

    app = _build_app(credentials=_get_git_credentials(), access=access)
    write_backend_state(port=resolved_port)
    logger.info("Backend state file written for pid=%s port=%s", os.getpid(), resolved_port)
    try:
        _serve(app, host=args.host, port=resolved_port)
    except Exception:
        logger.exception("arch-backend terminated during startup")
        raise
    finally:
        # Only ours: the record belongs to whichever process is serving, and a process that reached
        # this teardown without being that one must not take a live backend's pointer with it.
        logger.info("Removing this process's backend state file")
        remove_own_backend_state()
@as_the_system()
def _open_what_is_served(
    args: argparse.Namespace, parser: argparse.ArgumentParser, repo_root_path: Path, enterprise_root_path: Path | None,
) -> "AccessRuntime":
    """Open the access runtime and every engagement served, and serve them: the server's own work, so it
    acts as the system — a policy set taken up, an account purged after its retention, a transaction
    recovered, a group registry repaired are recorded as the system's, not the local user's or nobody's.

    Bound here and only here: the server that runs afterwards answers each request as whoever made it."""
    # Before anything is indexed: a backend that must not serve accounts as configured should say so at once.
    access = open_configured_access(parser.error, repo_root_path)
    serving = {served_engagement_name(repo_root_path, start=Path.cwd()): repo_root_path}
    serving |= engagements_also_served(args.also_serve, serving, parser.error)
    attached = attached_engagements_to_serve(access, serving, parser.error)
    try:
        opened = opened_at_start(serving, attached, enterprise_root_path, args)
    except RepositoryNotServable as refused:
        logger.error("Startup aborted — %s\nFix it and restart.", refused)
        sys.exit(1)
    _configure_server_state(opened, enterprise_root_path, args, access)
    return access


def _configure_server_state(
    opened: "list[tuple[str, ArtifactRepository, Path, bool]]", enterprise_root_path: Path | None,
    args: argparse.Namespace, access: "AccessRuntime",
) -> None:
    """Serve every opened engagement — each read-only where `args` says so for all, or its attachment
    does for it — and install the one write executor that authorizes each change against the engagement
    it is addressed to."""
    from src.infrastructure.backend.served_engagements import (
        ServingConditions,
        of_the_addressed_engagement,
        start_serving,
        stop_serving_everything,
    )
    from src.infrastructure.mcp.artifact_mcp.mutation_registration import install_mutation_executor
    from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
    from src.infrastructure.write.workspace_authorization import ServedAuthorizationSnapshots

    conditions = ServingConditions(enterprise_root_path, args.admin_mode)
    stop_serving_everything()
    for name, repo, root, read_only in opened:
        # The lifespan starts a watcher for each engagement served at start.
        start_serving(name, repo, root, conditions, read_only=args.read_only or read_only, watched=False)
        if args.read_only:
            from src.infrastructure.workspace.write_block_manager import block_repo
            block_repo(root, reason="read_only")

    install_mutation_executor(
        build_workspace_mutation_executor(
            ServedAuthorizationSnapshots(of_the_addressed_engagement), attribution=access.attribution_of,
        )
    )

if __name__ == "__main__":
    main()
