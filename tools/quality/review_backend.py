"""A fixture backend that can carry out reviews of the enterprise repository, with one review open, for a browser run.

The Review page is answered on a deployment whose enterprise repository is a clone with a remote, to an enterprise
maintainer, and holds something only when an engagement has published a working branch to that remote. This builds
a throwaway workspace, publishes a working branch to the fixture's enterprise remote as a proposing deployment would
(two added requirements and a relation between them, and a third requirement standing alone, the commit naming the
engagement and the proposer), serves it — not in admin mode, which reviewing does not need — on a free port, prints
one line of JSON saying where it is, and serves until its standard input closes.

    uv run python tools/quality/review_backend.py
    {"base_url": "http://127.0.0.1:41873", "review_id": "20261208-091402", ...}
"""

from __future__ import annotations

import argparse
import json
import signal
import subprocess
import sys
import tempfile
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from src.application.modeling.artifact_write_formatting import format_outgoing_markdown  # noqa: E402
from tools.quality.fixture_backend import fixture_backend  # noqa: E402
from tools.quality.fixture_workspace import FixtureWorkspace  # noqa: E402

REVIEW_ID = "20261208-091402"
BRANCH = f"arch/work-{REVIEW_ID}"
GATEWAY = ("REQ@1000000801.RvGw.payment-gateway-requirement", "Payment Gateway Requirement")
LEDGER = ("REQ@1000000802.RvLd.ledger-requirement", "Ledger Requirement")
#: Needs nothing and is needed by nothing: what is left for the reviewer to reject.
VAULT = ("REQ@1000000803.RvVt.card-vault-requirement", "Card Vault Requirement")


def _requirement(artifact_id: str, name: str) -> str:
    alias = artifact_id.split(".")[-1].replace("-", "_")
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: requirement\nname: {name}\nversion: 0.1.0\n"
        "status: draft\nlast-updated: '2026-01-01'\n---\n\n<!-- §content -->\n\n"
        f"## {name}\n\nProposed by an engagement for review.\n\n## Properties\n\n"
        "| Attribute | Value |\n|---|---|\n| (none) | (none) |\n\n<!-- §display -->\n\n### archimate\n\n"
        f"```yaml\nlabel: {name}\nalias: REQ_{alias}\n```\n"
    )


def _git(repo: Path, *args: str) -> None:
    subprocess.run(["git", "-C", str(repo), *args], check=True, capture_output=True)  # noqa: S603, S607


def publish_a_review(workspace: FixtureWorkspace) -> None:
    """Push a working branch to the enterprise remote, as a proposing deployment's submission does."""
    enterprise = workspace.enterprise_root
    folder = enterprise / "model" / "motivation" / "requirement"
    folder.mkdir(parents=True, exist_ok=True)
    _git(enterprise, "checkout", "-q", "-b", BRANCH)
    for artifact_id, name in (GATEWAY, LEDGER, VAULT):
        (folder / f"{artifact_id}.md").write_text(_requirement(artifact_id, name), encoding="utf-8")
    (folder / f"{GATEWAY[0]}.outgoing.md").write_text(format_outgoing_markdown(
        source_entity=GATEWAY[0], version="0.1.0", status="draft", last_updated="2026-01-01",
        connections=[{"connection_type": "archimate-association", "target_entity": LEDGER[0]}],
    ), encoding="utf-8")
    _git(enterprise, "add", "model")
    _git(enterprise, "commit", "-q", "-m", "Promoted work\n\nRequested-by: m.keller\nEngagement: ENG-PAYMENTS")
    _git(enterprise, "push", "-q", "origin", BRANCH)
    _git(enterprise, "checkout", "-q", "main")
    _git(enterprise, "branch", "-q", "-D", BRANCH)


def _stop(_signal: int, _frame: object) -> None:
    raise SystemExit(0)


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0]).parse_args(argv)
    signal.signal(signal.SIGTERM, _stop)
    with tempfile.TemporaryDirectory(prefix="arch-fixture-") as directory, fixture_backend(
        Path(directory), grow=publish_a_review,
    ) as backend:
        print(json.dumps({
            "base_url": backend.base_url, "port": backend.port, "review_id": REVIEW_ID,
            "gateway": GATEWAY[1], "ledger": LEDGER[1], "vault": VAULT[1],
        }), flush=True)
        # Until whoever started this closes the pipe: a run that dies takes the backend with it.
        sys.stdin.read()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
