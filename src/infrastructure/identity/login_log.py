"""One entry in the backend log for each login, whatever came of it. [ASVS 16.3.1]

Each entry says who (the account's opaque id, or `unknown`), from where (the client address the
authentication layer observed), how (the method) and what came of it, with the reason for a refusal.
It never carries a password, and never what was typed for a login no account answers to: that is as
likely to be a password typed into the wrong field as a name. A success is logged at INFO and a refusal
at WARNING, so a deployment that logs only warnings still has every refusal.
"""

from __future__ import annotations

import logging
from typing import Literal

from src.domain.identity.principal import PrincipalId

logger = logging.getLogger(__name__)

#: What an entry says where the account or the client address is not known.
UNKNOWN = "unknown"

LoginMethod = Literal["password", "single-sign-on", "password-link"]


def log_login(
    method: LoginMethod, *, client: str | None, account: PrincipalId | None, refused: str | None = None,
    detail: str | None = None,
) -> None:
    """Log one login: refused for `refused`, a reason of a fixed vocabulary, or succeeded where it is None.
    `detail` is what a provider's refusal said, quoted so that it cannot start an entry of its own."""
    who, where = account or UNKNOWN, client or UNKNOWN
    if refused is None:
        logger.info("Login succeeded: method=%s account=%s client=%s", method, who, where)
        return
    said = f" detail={detail!r}" if detail else ""
    logger.warning("Login refused: method=%s account=%s client=%s reason=%s%s", method, who, where, refused, said)
