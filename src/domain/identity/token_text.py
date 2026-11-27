"""The text of a personal access token: `arch_pat_<64 hex>_<8 hex>`.

The prefix makes a token recognisable to a secret scanner and to this product's own write path; the
trailing checksum (CRC-32 of everything before it) lets either tell a real token from a string that only
looks like one, without asking the identity store. The middle is 256 random bits.

This module writes the text and is the only reader of it: authentication asks it whether a bearer value
is a token at all, and the write path asks it whether content carries one.
"""

from __future__ import annotations

import re
import secrets
import zlib

TOKEN_PREFIX = "arch_pat_"

_TOKEN = re.compile(rf"{TOKEN_PREFIX}[0-9a-f]{{64}}_[0-9a-f]{{8}}")


def _checksum(body: str) -> str:
    return f"{zlib.crc32(body.encode('ascii')):08x}"


def mint_token_text() -> str:
    """A new token's text. Shown to its owner once; only a keyed hash of it is ever stored."""
    body = f"{TOKEN_PREFIX}{secrets.token_hex(32)}"
    return f"{body}_{_checksum(body)}"


def is_token_text(text: str) -> bool:
    """Whether `text` is exactly one well-formed token whose checksum holds."""
    return _TOKEN.fullmatch(text) is not None and _holds(text)


def token_texts_in(content: str) -> tuple[str, ...]:
    """Every well-formed token with a valid checksum that `content` carries, in order of appearance."""
    return tuple(found for found in _TOKEN.findall(content) if _holds(found))


def _holds(candidate: str) -> bool:
    body, _, checksum = candidate.rpartition("_")
    return checksum == _checksum(body)
