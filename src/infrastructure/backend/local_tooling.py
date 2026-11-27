"""How this project's own tools reach a backend that serves accounts: with a personal access token.

The stdio bridges, the write command line and the repair tool all talk to a backend over HTTP. Where that
backend serves accounts they are clients like any other, and present the token of whoever runs them: from
`ARCH_TOKEN`, or — preferred, so the token is in no process environment — from the file `ARCH_TOKEN_FILE`
names. With neither set nothing is presented, which is what a single-user backend expects.

The token goes to the address the tool was aimed at and nowhere else: it is attached as a header that is
not repeated on a redirect.
"""

from __future__ import annotations

from urllib.request import Request

from src.config.secret_files import secret_from_environment

#: The personal access token a tool presents, inline or as the path of a file holding it.
ENV_TOKEN = "ARCH_TOKEN"


def presented_token() -> str | None:
    """The token from `ARCH_TOKEN`, else from the file `ARCH_TOKEN_FILE` names; None for a backend that
    needs none."""
    return secret_from_environment(ENV_TOKEN)


def as_the_user(request: Request) -> Request:
    """`request`, carrying the token of whoever runs this tool where there is one."""
    token = presented_token()
    if token is not None:
        # Unredirected: urllib does not repeat such a header on the request a redirect leads to.
        request.add_unredirected_header("Authorization", f"Bearer {token}")
    return request
