"""An ASGI application served by uvicorn on a loopback port of its own, for what only a real connection
shows: the peer address the server reports, and this project's own HTTP clients."""

from __future__ import annotations

import socket
import threading
import time
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from typing import Any

import uvicorn


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


@contextmanager
def served_over_a_socket(
    app: Any, *, configured: Callable[..., uvicorn.Config] = uvicorn.Config,
) -> Iterator[str]:
    """The base URL `app` answers at while the block runs. `configured` builds the server's configuration
    from the application, a host and a port — the product's own, to serve as the product serves."""
    port = _free_port()
    server = uvicorn.Server(configured(app, host="127.0.0.1", port=port))
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()
    try:
        deadline = time.monotonic() + 20
        while not server.started:
            assert thread.is_alive() and time.monotonic() < deadline, "the server did not start"
            time.sleep(0.01)
        yield f"http://127.0.0.1:{port}"
    finally:
        server.should_exit = True
        thread.join(timeout=20)
