"""Which adapter the artifact verifier talks to for each I/O concern, defaulted where one is not given.

Its own mixin because resolving the adapters is one concern and `ArtifactVerifier` is at the
source-length ceiling. A default is the stdlib adapter where one exists; where the real one needs a
library or a subprocess — PlantUML syntax, decoding an icon picture — a verifier built without it
skips that check explicitly, and `build_artifact_verifier` is what supplies the real ones.
"""

from __future__ import annotations

import copy
import functools
from pathlib import Path
from typing import Any, Self

from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.application.verification.verifier_ports import (
    FileInventoryPort,
    IconLibrary,
    IncrementalStatePort,
    PumlSyntaxPort,
    StoredPictureInspector,
    VerifierScheduler,
)


class _VerifierAdapters:
    _puml_port: PumlSyntaxPort | None
    _scheduler_port: VerifierScheduler | None
    _inventory_port: FileInventoryPort | None
    _incremental_port: IncrementalStatePort | None
    _picture_inspector: StoredPictureInspector | None
    _icon_library: IconLibrary | None
    registry: ArtifactRegistry | None
    check_puml_syntax: bool
    _catalogs: Any
    _committed_repo: object | None
    _kind_bindings: Any

    def over(self, registry: ArtifactRegistry) -> Self:
        """This verifier, checking against `registry`: the same catalogs, ports and bindings over another
        state of the repository — the one a write has staged and not yet published."""
        return type(self)(  # type: ignore[call-arg]
            registry, check_puml_syntax=self.check_puml_syntax, catalogs=self._catalogs,
            committed_repo=self._committed_repo, puml_syntax=self._puml_port, scheduler=self._scheduler_port,
            file_inventory=self._inventory_port, incremental_state=self._incremental_port,
            picture_inspector=self._picture_inspector, icon_library=self._icon_library,
            kind_bindings=self._kind_bindings,
        )

    def _repo_root_for_path(self, path: Path) -> Path | None:
        if self.registry is None:
            return None
        resolved = path.resolve()
        for root in self.registry.repo_roots:
            try:
                resolved.relative_to(root)
                return root
            except ValueError:
                continue
        return None

    @property
    def icon_library(self) -> IconLibrary | None:
        """Where icon references resolve: the library given, else this verifier's own registry."""
        return self._icon_library if self._icon_library is not None else self.registry

    def with_icon_library(self, library: IconLibrary) -> Self:
        """This verifier, resolving icon references in *library* — for a write whose own earlier step
        added an icon the index has not been told of yet."""
        other = copy.copy(self)
        other._icon_library = library
        other.__dict__.pop("_diagram_rules", None)  # the one cached reading that captured the library
        return other

    @functools.cached_property
    def _puml_syntax(self) -> PumlSyntaxPort:
        if self._puml_port is not None:
            return self._puml_port
        from src.application.verification._verifier_stdlib_adapters import _NullPumlSyntax  # noqa: PLC0415

        return _NullPumlSyntax()

    @functools.cached_property
    def _scheduler(self) -> VerifierScheduler:
        if self._scheduler_port is not None:
            return self._scheduler_port
        from src.application.verification._verifier_stdlib_adapters import ThreadPoolVerifierScheduler  # noqa: PLC0415

        return ThreadPoolVerifierScheduler()

    @functools.cached_property
    def _inventory(self) -> FileInventoryPort:
        if self._inventory_port is not None:
            return self._inventory_port
        from src.application.verification._verifier_stdlib_adapters import FilesystemInventoryAdapter  # noqa: PLC0415

        return FilesystemInventoryAdapter()

    @functools.cached_property
    def _incremental(self) -> IncrementalStatePort:
        if self._incremental_port is not None:
            return self._incremental_port
        from src.application.verification._verifier_stdlib_adapters import (
            DefaultIncrementalStateAdapter,  # noqa: PLC0415
        )

        return DefaultIncrementalStateAdapter()
