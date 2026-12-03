"""What a personal access token may reach: a ceiling under its owner's own access, never above it.

A token reads by default and writes only when its owner chose that. It names the engagements it works
in, optionally narrowed to spaces. It reaches the assurance store only when opted in, and deletes there
— where nothing is versioned — only with a second opt-in. It cannot administer: the scope has no way to
say so, so no stored row and no request can ask for it.

The stored form is written and read here, by one pair of functions.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Literal

#: The action groups an operation belongs to (`application.operations.entry.ActionGroup`).
Action = Literal["read", "write", "administer"]


class TokenScopeInvalid(ValueError):
    """A scope that names no engagement, or a stored scope this reader cannot take as written."""


@dataclass(frozen=True, slots=True)
class TokenScope:
    engagements: frozenset[str]
    write: bool = False
    #: Spaces the token is narrowed to; empty means every space of its engagements.
    spaces: frozenset[str] = frozenset()
    assurance: bool = False
    #: Permits deleting what no version history can restore: assurance nodes, analyses, baselines.
    destructive: bool = False

    def __post_init__(self) -> None:
        if not self.engagements or not all(self.engagements):
            raise TokenScopeInvalid("A token names at least one engagement.")

    def admits_action(self, action: Action) -> bool:
        """Whether the token's ceiling reaches `action`. Administration is never within it."""
        return action == "read" or (action == "write" and self.write)

    def admits_engagement(self, engagement: str) -> bool:
        return engagement in self.engagements

    def admits_space(self, space: str | None) -> bool:
        """Whether the token reaches an engagement's content in `space` — None for content in no space, or
        for the engagement as a whole. A token named no spaces is not narrowed; one that names some reaches
        those and nothing of the engagement outside them."""
        return not self.spaces or space in self.spaces

    def to_record(self) -> dict[str, object]:
        return {
            "engagements": sorted(self.engagements),
            "write": self.write,
            "spaces": sorted(self.spaces),
            "assurance": self.assurance,
            "destructive": self.destructive,
        }

    @classmethod
    def from_record(cls, record: Mapping[str, object]) -> TokenScope:
        """The scope `to_record` wrote. A record missing a field, or carrying another type, is refused."""
        try:
            return cls(
                engagements=_names(record["engagements"]),
                write=_flag(record["write"]),
                spaces=_names(record["spaces"]),
                assurance=_flag(record["assurance"]),
                destructive=_flag(record["destructive"]),
            )
        except KeyError as exc:
            raise TokenScopeInvalid(f"A stored token scope lacks {exc.args[0]!r}.") from exc


def _names(value: object) -> frozenset[str]:
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise TokenScopeInvalid(f"Expected a list of names in a stored token scope, got {value!r}.")
    return frozenset(value)


def _flag(value: object) -> bool:
    if not isinstance(value, bool):
        raise TokenScopeInvalid(f"Expected true or false in a stored token scope, got {value!r}.")
    return value
