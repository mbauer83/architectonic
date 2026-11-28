"""Which repositories a deployment maintains, and which it only pulls (B81).

A deployment owns its engagement repository and pushes it. Its enterprise repository is maintained
upstream and only pulled, unless the deployment says it owns that tier too — with the same admin mode
the backend takes for enterprise writes. What a deployment does not maintain it does not write: not a
format upgrade, and not the generated files a format or an ontology change would refresh, since either
leaves the clone with changes its remote does not have.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True, slots=True)
class RepositoryTiers:
    """The repositories this deployment maintains, and the enterprise tiers it only reads."""

    maintained: tuple[Path, ...]
    owned_upstream: tuple[Path, ...]


def classify_tiers(*, repo_roots: list[Path], enterprise_roots: list[Path], admin_mode: bool) -> RepositoryTiers:
    """Every named repository root is maintained; an enterprise root only where this deployment owns it."""
    maintained = list(dict.fromkeys(repo_roots))
    upstream: list[Path] = []
    for root in dict.fromkeys(enterprise_roots):
        if root in maintained:
            continue
        (maintained if admin_mode else upstream).append(root)
    return RepositoryTiers(maintained=tuple(maintained), owned_upstream=tuple(upstream))
