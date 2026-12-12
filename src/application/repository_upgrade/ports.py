"""Ports for the `arch-repair upgrade` framework.

`RepoUpgradeView` gives a step's pure `detect()` read access to one repo root.
`RepoUpgradeWriter` is the only way `apply()` may mutate that repo, so every step's write
surface goes through the same adapter (filesystem in production, in-memory in tests).
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Protocol

from src.domain.repository.repository_upgrade import AppliedFinding, ScannedSurface, UpgradeFinding

if TYPE_CHECKING:
    from src.application.runtime_catalogs import RuntimeCatalogs
    from src.application.verification.artifact_verifier_registry import ArtifactRegistry


@dataclass(frozen=True)
class RetypedDiagrams:
    """The diagrams a retype respelled: each that records the relation, and those of them whose body the product
    does not draw, which it kept as drawn — they show the old type until drawn again."""

    recording: tuple[str, ...]
    kept_as_drawn: tuple[str, ...]


class RepoUpgradeView(Protocol):
    """Read-only access to one repo root, for a step's `detect()`."""

    @property
    def root(self) -> Path: ...

    def read_text(self, relative_path: str) -> str | None:
        """Return file contents, or None if the file does not exist."""
        ...

    def list_files(self, relative_glob: str) -> list[str]:
        """Return relative paths (POSIX-style, sorted) matching *relative_glob* under root."""
        ...

    @property
    def applied_step_ids(self) -> frozenset[str]:
        """Step ids already stamped as applied in this repo's `.arch-repo/config.yaml`."""
        ...

    @property
    def recorded_format_contract_version(self) -> str | None:
        """`format_contract_version` already stamped in `.arch-repo/config.yaml`, if any."""
        ...

    @property
    def known_entity_type_names(self) -> frozenset[str]:
        """Entity type names the currently-registered ontology modules recognize."""
        ...

    @property
    def catalogs(self) -> RuntimeCatalogs:
        """The registered ontology and diagram-type catalogs, for a step whose question only they answer.

        Which keys of a diagram's `diagram-entities` hold records, and whether its body is reconciled
        from its bindings, are statements its diagram type makes. A step that read them any other way
        would be a second answer to a question the verifier already asks of the same catalog.

        Its viewpoints are the ones the product ships, merged with no repository's: the merge refuses a
        slug two tiers define, and a repository defining one the product has started to ship is a state
        an upgrade exists to repair.
        """
        ...

    @property
    def registry(self) -> ArtifactRegistry:
        """This repository's model as the verifier reads it, for a step that must answer a question exactly as
        a verification rule does — which element a diagram's alias stands for, which connections fit a drawn
        relation — so that what it repairs is what the rule then accepts."""
        ...


class RepoUpgradeWriter(Protocol):
    """The only mutation surface a step's `apply()` may use."""

    def write_text(self, relative_path: str, content: str) -> None: ...

    def move_file(self, relative_from: str, relative_to: str) -> None:
        """Move a file within the repo, creating the destination's directory.

        Here because a repository's derived output is not text and cannot be healed by
        rewriting it: a rendered PNG filed under a collection's former slug has to be moved,
        byte for byte. Reading it out and writing it back through `write_text` would corrupt
        it, and reaching past the writer to the filesystem would put one step's mutations
        outside the surface every other step goes through.
        """
        ...

    def retype_connection(self, source: str, target: str, from_type: str, to_type: str) -> RetypedDiagrams:
        """Retype the stored relation `source —from_type→ target` to `to_type`, through the product's write
        path: its file re-composed and verified, every diagram recording it respelled and drawn again.

        Here because a retype is not text: the relation's id is derived from its type, so the diagrams that
        name it change with it, and only the write path knows every place that names it. Answers the diagrams
        that record it and those kept as drawn by hand, which may still draw the old type; raises ValueError
        where it is refused.
        """
        ...

    def rebuild_index(self) -> None:
        """Rebuild the disk-backed index after all steps have applied their rewrites."""
        ...

    def stamp_applied_steps(self, step_ids: frozenset[str], *, format_contract_version: str) -> None:
        """Record `format_contract_version` + applied step ids in `.arch-repo/config.yaml`."""
        ...


class UpgradeStep(Protocol):
    id: str
    version: int
    description: str
    scanned_surface: ScannedSurface

    def detect(self, view: RepoUpgradeView) -> list[UpgradeFinding]:
        """Pure: no I/O beyond reading through *view*, no mutation."""
        ...

    def apply(
        self,
        view: RepoUpgradeView,
        writer: RepoUpgradeWriter,
        findings: list[UpgradeFinding],
    ) -> list[AppliedFinding]:
        """Rewrite every finding through *writer*; idempotent.

        The framework (`apply_repository`) filters out non-auto-migratable findings before
        calling this — every finding in *findings* is guaranteed `auto_migratable=True`, so
        a step never needs to check that flag itself. A step whose `detect()` only ever
        produces manual (`auto_migratable=False`) findings — e.g. a diagnostic-only
        catch-all — will simply never have this method invoked; implement it to return `[]`.
        """
        ...
