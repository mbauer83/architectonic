"""A request made by the operator of this machine, through this project's own command line.

Some operations change what the running process may do rather than what the repository holds:
authorizing it to open the confidential store is one. No principal exists yet to ask, so such an
operation is accepted only when two things say an operator on this machine sent it:

* **the client is on the loopback**, so nothing elsewhere on the network can reach it, a reverse
  proxy on another host included (a proxied request arrives from the proxy's address);
* **it carries no header a reverse proxy adds** (`PROXY_TRACE_HEADERS`). A proxy on this machine, or a
  sidecar in the backend's network namespace, connects from the loopback too, and what it relays may
  have come from anywhere. The server no longer rewrites the peer from a forwarding header before the
  application sees it (`arch_backend.server_config`), so the trace itself is what tells a relayed
  request from the operator's own. Presence refuses; the value is never read or believed here;
* **it carries `OPERATOR_REQUEST_HEADER`**, which a browser will not attach to a cross-origin
  request without a preflight this backend does not grant, so a web page in the operator's browser
  cannot send it either.

The command line sets the header. The GUI this backend serves sets it for one operation, supplying
a git credential a remote asked for (`PUT /api/sync/credentials`): the page is same-origin, so it
may attach a custom header, and the two loopback conditions still exclude a GUI reached through a proxy.
The assurance store's authorization stays with the command line.
"""

from __future__ import annotations

from starlette.requests import Request

from src.infrastructure.backend.bind_policy import is_loopback

#: The header this project's command line sends with an operator request.
OPERATOR_REQUEST_HEADER = "X-Arch-Operator-Request"
OPERATOR_REQUEST_VALUE = "1"

#: Headers a reverse proxy adds to the requests it relays. This project's command line and the page
#: the backend serves send none of them.
PROXY_TRACE_HEADERS = ("forwarded", "x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "via")


def operator_request_headers() -> dict[str, str]:
    """The headers a client attaches to make its request an operator request."""
    return {OPERATOR_REQUEST_HEADER: OPERATOR_REQUEST_VALUE}


def is_local_operator_request(request: Request) -> bool:
    """Whether `request` came straight from this machine's loopback and carries the operator header."""
    client = request.client
    return (
        client is not None
        and is_loopback(client.host)
        and request.headers.get(OPERATOR_REQUEST_HEADER) == OPERATOR_REQUEST_VALUE
        and not any(name in request.headers for name in PROXY_TRACE_HEADERS)
    )
