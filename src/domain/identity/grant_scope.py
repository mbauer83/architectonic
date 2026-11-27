"""What a role is granted on: the whole deployment, one engagement, or one space of an engagement.

A role assignment in the identity store names its scope as text. This module writes that text and is the
only reader of it, so the store, the policy engine's entity names and the administration surface agree on
what `engagement:ENG-A` means.

Names are the workspace's engagement names and the space registry's stable ids. A separator inside one
would make two scopes read alike, so a name containing `/` or `:` is refused.
"""

from __future__ import annotations

from dataclasses import dataclass

_DEPLOYMENT = "deployment"
_ENGAGEMENT = "engagement:"
_SPACE = "space:"


class GrantScopeInvalid(ValueError):
    """Text that names no scope, or a name a scope cannot carry."""


def _name(text: str) -> str:
    if not text or "/" in text or ":" in text or text != text.strip():
        raise GrantScopeInvalid(f"Not a name a scope can carry: {text!r}.")
    return text


@dataclass(frozen=True, slots=True)
class GrantScope:
    """`engagement` and `space` both None is the deployment."""

    engagement: str | None = None
    space: str | None = None

    def __post_init__(self) -> None:
        if self.space is not None and self.engagement is None:
            raise GrantScopeInvalid("A space is a space of an engagement.")
        for part in (self.engagement, self.space):
            if part is not None:
                _name(part)

    @property
    def text(self) -> str:
        if self.engagement is None:
            return _DEPLOYMENT
        if self.space is None:
            return f"{_ENGAGEMENT}{self.engagement}"
        return f"{_SPACE}{self.engagement}/{self.space}"

    @classmethod
    def from_text(cls, text: str) -> GrantScope:
        if text == _DEPLOYMENT:
            return cls()
        if text.startswith(_ENGAGEMENT):
            return cls(engagement=_name(text.removeprefix(_ENGAGEMENT)))
        if text.startswith(_SPACE):
            engagement, separator, space = text.removeprefix(_SPACE).partition("/")
            if separator:
                return cls(engagement=_name(engagement), space=_name(space))
        raise GrantScopeInvalid(f"Not a grant scope: {text!r}.")

    def within(self, other: GrantScope) -> bool:
        """Whether a grant on this scope is inside what `other` covers."""
        if other.engagement is None:
            return True
        if self.engagement != other.engagement:
            return False
        return other.space is None or self.space == other.space


DEPLOYMENT_SCOPE = GrantScope()
