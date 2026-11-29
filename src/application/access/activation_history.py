"""An activation as the history of activations lists it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ActivationEntry:
    """One activation: when, by whom, and what the set was evaluated with. The policy text and the grid
    it produced are read one activation at a time."""

    sequence: int
    at: int
    by: str
    policy_digest: str
    schema_digest: str
    engine_version: str
    #: How many cells were held back under it when it was last compared.
    held_back: int
