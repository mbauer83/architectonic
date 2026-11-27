"""Content that carries a personal access token is not stored.

A token pasted into an entity's description, a document or a diagram body would be readable by everyone who
can read that artifact, and by every agent that reads it for them; in an engagement repository it would be
in git history for good. So what enters through a write — a request body, a tool's arguments — is looked
through for a well-formed token (`token_text.token_texts_in`: prefix, length and a checksum that holds) and
the write is refused if one is there. Prose that only names the format carries no token and is stored.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from src.domain.identity.token_text import token_texts_in

CREDENTIAL_IN_CONTENT: Final = "credential_in_content"
REFUSAL = (
    "This content contains a personal access token. It was not stored. Remove the token — and revoke it "
    "if it has been shown anywhere it should not have been."
)


def carries_a_token(content: object) -> bool:
    """Whether `content` — text, bytes, or a structure of them — holds a well-formed token anywhere."""
    match content:
        case str():
            return bool(token_texts_in(content))
        case bytes() | bytearray():
            return bool(token_texts_in(bytes(content).decode("latin-1")))
        case Mapping():
            return any(carries_a_token(key) or carries_a_token(value) for key, value in content.items())
        case Sequence():
            return any(carries_a_token(item) for item in content)
        case _:
            return False
