"""The ModuleCatalog-backed DiagramTypeCatalog: which diagram types are registered, and what each says of itself.

Its Protocol is `catalogs.DiagramTypeCatalog`, beside the other catalogue Protocols.
"""

from __future__ import annotations

import functools
from collections.abc import Mapping

from src.domain.modules.module_catalog import ModuleCatalog
from src.domain.ontology_representation.ontology_protocol import DiagramTypeModule
from src.domain.ontology_representation.renderer_capabilities import StoreGraphProjectingDiagramType


def _display_connection_label(conn_type: str) -> str:
    return conn_type.removeprefix("archimate-")


class DiagramTypeCatalogImpl:
    """ModuleCatalog-backed DiagramTypeCatalog."""

    def __init__(self, catalog: ModuleCatalog) -> None:
        self._catalog = catalog

    @functools.cached_property
    def _suppressed(self) -> frozenset[str]:
        return frozenset(
            _display_connection_label(str(name)).lower()
            for name, info in self._catalog.all_connection_types().items()
            if not info.show_stereotype
        )

    def suppressed_stereotype_tokens(self) -> frozenset[str]:
        return self._suppressed

    def diagram_type_domain(self, name: str) -> str | None:
        dt = self._catalog.find_diagram_type(name)
        if dt is None:
            return None
        domains = {
            info.hierarchy[0]
            for info in dt.effective_entity_types().values()
            if not info.internal and info.hierarchy
        }
        non_common = {d for d in domains if d != "common"}
        if len(non_common) == 1:
            return next(iter(non_common))
        if not non_common and len(domains) == 1:
            return next(iter(domains))
        return None

    def get_diagram_type(self, name: str) -> DiagramTypeModule:
        return self._catalog.get_diagram_type(name)

    def find_diagram_type(self, name: str) -> DiagramTypeModule | None:
        return self._catalog.find_diagram_type(name)

    def all_diagram_types(self) -> Mapping[str, DiagramTypeModule]:
        return self._catalog.all_diagram_types()

    @functools.cached_property
    def _store_projected(self) -> frozenset[str]:
        return frozenset(
            name for name, dt in self._catalog.all_diagram_types().items()
            if isinstance(dt, StoreGraphProjectingDiagramType)
        )

    def store_projected_diagram_types(self) -> frozenset[str]:
        """Types whose content is projected from a store graph rather than read from a repository file.

        This is what separates the diagrams a file-backed listing must skip from the ones it owns:
        such a type has no artifact on disk to list, open or group. Asking the capability protocol is
        exact, where a hand-kept list of names drifts and a module-class test only coincides with the
        answer — GSN is assurance work but lives in the repository like any other diagram.
        """
        return self._store_projected
