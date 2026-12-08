"""What one reader reaches of a store, asked of an id: for content held outside the store that names the model.

A candidate, say, is stored beside the model and names entities, relations and diagrams by id. Whether its
reader may see one is the store's own judgement (`scoped_store`): the reader's reading of the store either
answers for the id or does not. What this adds is the one distinction a scoped store deliberately does not
make — between an id the reader may not see and an id of nothing — because content outside the store must
keep what its reader cannot see (it is hidden, not gone) and refuse what they newly name (either way).
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.artifacts.scoped_store import read_through
from src.application.artifacts.visibility import UNRESTRICTED, VisibilityScope
from src.application.ports import ReadableArtifactStore


@dataclass(frozen=True, slots=True)
class StoreReach:
    """*seen*, the reader's reading of *whole*."""

    whole: ReadableArtifactStore
    seen: ReadableArtifactStore

    @classmethod
    def of(cls, store: ReadableArtifactStore, scope: VisibilityScope) -> StoreReach:
        seen = read_through(store, scope)
        return cls(read_through(store, UNRESTRICTED), seen)

    def sees(self, reference: str) -> bool:
        """False only where *reference* names stored content the reader may not see."""
        return self.seen is self.whole or self.finds(reference) or self.whole.summarize_artifact(reference) is None

    def finds(self, reference: str) -> bool:
        """True where the reader reads stored content by *reference*."""
        return self.seen.summarize_artifact(reference) is not None
