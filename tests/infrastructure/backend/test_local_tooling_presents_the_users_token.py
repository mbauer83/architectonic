"""This project's own tools reach a backend that serves accounts as whoever runs them. [I-9]

The bridge's identity probe, the write command line and the repair tool carried no credential, so against
a backend with `auth.mode: required` the probe read "cannot confirm" and the command line was refused.
They present `ARCH_TOKEN` / `ARCH_TOKEN_FILE` now — to the backend they were aimed at, and not to wherever
that backend redirects them.
"""

from __future__ import annotations

import json
import threading
from collections.abc import Iterator
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import ClassVar
from urllib.request import Request, urlopen

import pytest

from src.infrastructure.backend.backend_probe import probe_backend_identity
from src.infrastructure.backend.local_tooling import ENV_TOKEN, as_the_user
from src.infrastructure.cli import backend_write

_TOKEN = "arch_pat_" + "ab" * 32 + "_00000000"
_IDENTITY = {"repo_roots": ["/srv/engagement"], "software_version": "0.13.0"}


class _Backend(BaseHTTPRequestHandler):
    """Admits a bearer of the token and nobody else; `/elsewhere` sends the caller to another server."""

    seen: ClassVar[list[tuple[str, str | None]]] = []
    elsewhere: ClassVar[str] = ""

    def _answer(self) -> None:
        presented = self.headers.get("Authorization")
        _Backend.seen.append((self.path, presented))
        if self.path == "/elsewhere":
            self.send_response(302)
            self.send_header("Location", _Backend.elsewhere)
            self.end_headers()
            return
        if presented != f"Bearer {_TOKEN}":
            self.send_response(401)
            self.end_headers()
            return
        body = json.dumps(_IDENTITY if self.path == "/api/backend-identity" else {"ok": True}).encode()
        self.send_response(200)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    do_GET = do_POST = _answer  # noqa: N815

    def log_message(self, *_args: object) -> None:
        pass


class _Elsewhere(BaseHTTPRequestHandler):
    seen: ClassVar[list[str | None]] = []

    def do_GET(self) -> None:  # noqa: N802
        _Elsewhere.seen.append(self.headers.get("Authorization"))
        self.send_response(200)
        self.send_header("Content-Length", "2")
        self.end_headers()
        self.wfile.write(b"{}")

    def log_message(self, *_args: object) -> None:
        pass


def _serving(handler: type[BaseHTTPRequestHandler]) -> Iterator[str]:
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_address[1]}"
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=5)


@pytest.fixture
def backend() -> Iterator[str]:
    _Backend.seen.clear()
    yield from _serving(_Backend)


@pytest.fixture
def elsewhere() -> Iterator[str]:
    _Elsewhere.seen.clear()
    for address in _serving(_Elsewhere):
        _Backend.elsewhere = f"{address}/landing"
        yield address


@pytest.fixture
def token_file(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    path = tmp_path / "token"
    path.write_text(_TOKEN + "\n")
    path.chmod(0o600)
    monkeypatch.delenv(ENV_TOKEN, raising=False)
    monkeypatch.setenv(f"{ENV_TOKEN}_FILE", str(path))
    return path


@pytest.fixture
def no_token(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENV_TOKEN, raising=False)
    monkeypatch.delenv(f"{ENV_TOKEN}_FILE", raising=False)


@pytest.mark.usefixtures("token_file")
def test_the_identity_probe_is_answered_by_a_backend_that_serves_accounts(backend: str) -> None:
    identity = probe_backend_identity(backend)

    assert identity is not None
    assert identity.software_version == "0.13.0"


@pytest.mark.usefixtures("no_token")
def test_without_a_token_the_probe_cannot_confirm_and_presents_nothing(backend: str) -> None:
    assert probe_backend_identity(backend) is None
    assert _Backend.seen == [("/api/backend-identity", None)]


@pytest.mark.usefixtures("token_file")
def test_the_write_command_line_is_admitted_with_the_token(backend: str) -> None:
    assert backend_write.post(backend, "/api/entities", b"{}", "application/json") == {"ok": True}


@pytest.mark.usefixtures("no_token")
def test_and_refused_without_it(backend: str) -> None:
    with pytest.raises(backend_write.BackendRefusal):
        backend_write.post(backend, "/api/entities", b"{}", "application/json")


@pytest.mark.usefixtures("token_file")
def test_the_token_does_not_follow_a_redirect_to_another_server(backend: str, elsewhere: str) -> None:
    with urlopen(as_the_user(Request(f"{backend}/elsewhere")), timeout=5) as response:
        assert response.status == 200

    assert _Backend.seen == [("/elsewhere", f"Bearer {_TOKEN}")]
    assert _Elsewhere.seen == [None]
