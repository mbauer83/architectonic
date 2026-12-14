"""A backend serving a disposable copy of the self-model, with an assurance store of its own, for a browser run.

The browser suite drives the bundled self-describing model and needs an open assurance store. On a developer
machine the backend that has both is the developer's own, on its own port, with its own store — which a
gate must neither address nor write. Each stage that ran the browser specs therefore assembled a scratch
deployment by hand: a copy of the engagement repository, an empty enterprise clone, a settings
document, a store, the seed, imported guidance, a free port. This is that assembly, once, the way CI's
browser job does it, with every assurance seam inside the scratch root (`fixture_workspace.assurance_child_env`)
and the guidance cache there too: the wizard's composed domain context renders only from imported guidance,
and the cache a deployment without one of its own reads is the developer's.

It prints one line of JSON saying where the backend is, and serves until it is sent SIGTERM or interrupted;
the backend is stopped and the scratch root removed on the way out, unless `--root` names one to keep.

    uv run python tools/quality/self_model_backend.py &      # --guidance-source <path|url> to import another
    {"base_url": "http://127.0.0.1:41873", "port": 41873, "root": "/tmp/arch-self-model-…", "pid": 4711}
    E2E_BASE_URL=http://127.0.0.1:41873 npm run test:e2e -- diagram
    kill 4711

Build the frontend first (`npm run build`): the backend serves the built SPA, which is what the specs drive.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from collections.abc import Iterator
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from tools.quality import fixture_workspace  # noqa: E402
from tools.quality.fixture_backend import (  # noqa: E402
    STARTUP_TIMEOUT_SECONDS,
    _await_ready,
    _free_port,
    _stop,
)

ENGAGEMENT = "ENG-ARCH-REPO"
_ENGAGEMENT_REPOSITORY = Path("engagements") / ENGAGEMENT / "architecture-repository"
_WORKSPACE = f"""\
engagements:
  active: {ENGAGEMENT}
  available:
    {ENGAGEMENT}:
      local: {_ENGAGEMENT_REPOSITORY}
enterprise:
  git:
    url: "{{enterprise_remote}}"
    branch: main
    path: enterprise-repository
"""
#: The guidance CI's browser job imports: the committed settings' default source.
_COMMITTED_SETTINGS = REPO_ROOT / "config" / "settings.yaml"
#: Where the scratch deployment's guidance cache lives, under its root.
GUIDANCE_CACHE = "guidance-cache"
#: What a caller's shell may hold that would point a child at another deployment.
_OF_ANOTHER_DEPLOYMENT = ("ARCH_MCP_WORKSPACE", "ARCH_TOKEN", "ARCH_TOKEN_FILE")


def _copy_of_the_self_model(root: Path) -> tuple[Path, Path]:
    """The engagement repository copied under *root*, beside an empty enterprise repository with a remote.

    The enterprise repository holds the engagement's configuration and schemata and nothing else: a
    definition lives in one tier, and a copied `viewpoints.yaml` makes every viewpoint a duplicate across
    the two, which the backend refuses to start on.
    """
    engagement, enterprise = fixture_workspace._roots(root, ENGAGEMENT)
    shutil.copytree(REPO_ROOT / _ENGAGEMENT_REPOSITORY, engagement)
    (enterprise / "model").mkdir(parents=True)
    (enterprise / ".arch-repo").mkdir()
    shutil.copy(engagement / ".arch-repo" / "config.yaml", enterprise / ".arch-repo" / "config.yaml")
    shutil.copytree(engagement / ".arch-repo" / "schemata", enterprise / ".arch-repo" / "schemata")
    # Declared a clone of its remote, as a deployment's enterprise repository is, so the backend polls it: the
    # poll is what reconciles a submitted branch with the decisions taken on it.
    remote = str((root / "remotes" / "enterprise.git").resolve())
    (root / "arch-workspace.yaml").write_text(_WORKSPACE.format(enterprise_remote=remote), encoding="utf-8")
    # A git repository with a remote, as a deployment's enterprise clone is: promoted work goes onto a working
    # branch of it, and a directory that is not one refuses every promotion.
    fixture_workspace._init_git(enterprise, root / "remotes" / "enterprise.git")
    return engagement, enterprise


def _child_env(root: Path, engagement: Path, enterprise: Path) -> dict[str, str]:
    env = fixture_workspace.fixture_child_env(root, engagement, enterprise)
    for name in _OF_ANOTHER_DEPLOYMENT:
        env.pop(name, None)
    return {**env, "PYTHONPATH": os.pathsep.join(filter(None, [str(REPO_ROOT), env.get("PYTHONPATH")]))}


def committed_guidance_source() -> str:
    """The guidance source the committed settings name, which CI's browser job imports."""
    from src.domain.yaml_documents import parse_yaml

    settings: dict[str, object] = parse_yaml(_COMMITTED_SETTINGS.read_text(encoding="utf-8")) or {}
    guidance = settings.get("guidance") or {}
    source = guidance.get("default_source") if isinstance(guidance, dict) else None
    if not isinstance(source, str) or not source:
        raise SystemExit(f"{_COMMITTED_SETTINGS} names no guidance.default_source; pass --guidance-source")
    return source


def import_guidance(root: Path, env: dict[str, str], source: str) -> Path:
    """Import the guidance at *source* into a cache under *root*, which the scratch settings name.

    The settings document is the fixture's (`fixture_workspace.assurance_settings_document`); this adds
    `deployment.guidance_cache_root` to it, so the import and the backend read the same cache and neither
    reads or writes the one a deployment without its own falls back to. Answers the cache directory.
    """
    import yaml

    from src.domain.yaml_documents import parse_yaml

    settings = fixture_workspace.assurance_settings_document(root)
    document: dict[str, dict[str, object]] = parse_yaml(settings.read_text(encoding="utf-8")) or {}
    cache = root / GUIDANCE_CACHE
    document.setdefault("deployment", {})["guidance_cache_root"] = str(cache)
    settings.write_text(str(yaml.safe_dump(document, default_flow_style=False)), encoding="utf-8")
    subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", "src.infrastructure.cli.arch_import_guidance", "--source", source],
        cwd=str(root), env=env, check=True, capture_output=True,
    )
    return cache


@contextlib.contextmanager
def self_model_backend(root: Path, guidance_source: str | None = None) -> Iterator[tuple[str, int]]:
    """Serve a copy of the self-model from the empty directory *root*; yields the base URL and the port.

    The guidance imported is *guidance_source*, or the committed settings' default as CI imports it."""
    engagement, enterprise = _copy_of_the_self_model(root)
    fixture_workspace._build_assurance_store(root, ENGAGEMENT)
    env = _child_env(root, engagement, enterprise)
    import_guidance(root, env, guidance_source or committed_guidance_source())
    subprocess.run(  # noqa: S603 - fixed argv, no shell
        [sys.executable, "-m", "src.infrastructure.workspace.workspace_init"],
        cwd=str(root), env=env, check=True, capture_output=True,
    )
    fixture_workspace._arch_assurance(
        root, "import", str(engagement / ".arch-repo" / "assurance-seed.json"), "--replace",
        engagement_name=ENGAGEMENT,
    )
    port = _free_port()
    base_url = f"http://127.0.0.1:{port}"
    log = root / "backend.log"
    with log.open("wb") as sink:
        process = subprocess.Popen(  # noqa: S603 - fixed argv, no shell
            [
                sys.executable, "-m", "src.infrastructure.backend.arch_backend",
                "--repo-root", str(engagement), "--enterprise-root", str(enterprise),
                "--host", "127.0.0.1", "--port", str(port),
            ],
            cwd=str(REPO_ROOT), stdout=sink, stderr=subprocess.STDOUT, env=env,
        )
        try:
            _await_ready(base_url, process, log, time.monotonic() + STARTUP_TIMEOUT_SECONDS)
            yield base_url, port
        finally:
            _stop(process)


def _until_told_to_stop() -> None:
    """Until the process is sent SIGTERM or interrupted; the backend is stopped on the way out."""
    told = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: told.set())
    signal.signal(signal.SIGINT, lambda *_: told.set())
    while not told.wait(timeout=1):
        pass


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--root", type=Path, default=None, help="an empty or absent directory to build in and keep")
    parser.add_argument(
        "--guidance-source", default=None,
        help="the guidance document to import (path or URL); the committed settings' default otherwise",
    )
    args = parser.parse_args(argv)
    with contextlib.ExitStack() as stack:
        root: Path = args.root or Path(stack.enter_context(tempfile.TemporaryDirectory(prefix="arch-self-model-")))
        root.mkdir(parents=True, exist_ok=True)
        if any(root.iterdir()):
            parser.error(f"{root} is not empty; a scratch deployment is built from nothing")
        base_url, port = stack.enter_context(self_model_backend(root, args.guidance_source))
        print(json.dumps({"base_url": base_url, "port": port, "root": str(root), "pid": os.getpid()}), flush=True)
        _until_told_to_stop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
