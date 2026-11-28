"""What a reader of the repository may see: stated wherever the repository is read, never assumed.

Every `ArtifactRepository` is constructed with a `VisibilityScope`, so there is no read that was made
without deciding whose eyes it is for. A request's repository carries the scope of its principal; code
that reads for the system itself — verification, the write path, index maintenance — says
`scope=UNRESTRICTED` in so many words, and each such place is one search away.

A scope names content the way the index stores it: by tier, kind and group. Which groups a principal
reaches follows from the scope mask and from which space each group is in; that translation is the access
layer's. This module only carries the answer to where the rows are selected.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final, Literal

Tier = Literal["engagement", "enterprise"]

#: A group name standing for content of a kind that is in no group at all.
UNGROUPED = ""


@dataclass(frozen=True, slots=True)
class Readable:
    """One kind of content in one tier: all of it, or the groups named."""

    tier: Tier
    kind: str
    #: None: every group of the kind in the tier, grouped or not. Otherwise exactly these group names;
    #: `UNGROUPED` among them admits the content that is in none.
    groups: frozenset[str] | None = None


@dataclass(frozen=True, slots=True)
class VisibilityScope:
    """The content a reader may see. `readable` None is everything."""

    readable: tuple[Readable, ...] | None

    @classmethod
    def of(cls, readable: tuple[Readable, ...]) -> VisibilityScope:
        return cls(readable)

    @property
    def is_unrestricted(self) -> bool:
        return self.readable is None

    def admits(self, tier: Tier, kind: str, group: str | None) -> bool:
        """Whether content of `kind` in `group` of `tier` is within the scope."""
        if self.readable is None:
            return True
        return any(
            entry.tier == tier and entry.kind == kind
            and (entry.groups is None or (group or UNGROUPED) in entry.groups)
            for entry in self.readable
        )


#: Everything, for the system's own reads. Said where it is meant; it is never a default.
UNRESTRICTED: Final = VisibilityScope(None)
