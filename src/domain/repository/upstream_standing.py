"""How a clone's checked-out branch stands against the branch it tracks."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class UpstreamStanding:
    """How a checked-out branch stands against the branch it tracks, as that was last fetched.

    Ahead: commits nobody has published. Behind: commits the remote holds that this clone does not yet."""

    upstream: str
    ahead: int
    behind: int

    def to_dict(self) -> Mapping[str, object]:
        return {"upstream": self.upstream, "ahead": self.ahead, "behind": self.behind}
