"""Meta-ontology shortnames, as a picker, a filter or a guidance source names them, resolved to the
registered ontology module behind each."""

from __future__ import annotations

from src.domain.modules.module_registry import ModuleRegistry
from src.domain.ontology_representation.ontology_protocol import OntologyModule

_META_ONTOLOGY_ALIASES: dict[str, str] = {
    "archimate-4": "archimate-4-0",
    "sysml-v2": "sysml_v2_min",
}


def registered_meta_ontology_values(registry: ModuleRegistry) -> frozenset[str]:
    """Return meta-ontology aliases whose backing ontology modules are active."""
    return frozenset(
        alias for alias, module_name in _META_ONTOLOGY_ALIASES.items() if registry.find_ontology(module_name)
    )


def resolve_meta_ontology_artifact_types(
    meta_ontology: str, registry: ModuleRegistry
) -> frozenset[str] | None:
    """Return allowed artifact type names for a meta-ontology shortname, or None for no filter."""
    if not meta_ontology:
        return None
    module_name = _META_ONTOLOGY_ALIASES.get(meta_ontology)
    if not module_name:
        return frozenset()
    om = registry.find_ontology(module_name)
    return frozenset(om.entity_types.keys()) if om else frozenset()


def resolve_meta_ontology_module(meta_ontology: str, registry: ModuleRegistry) -> OntologyModule | None:
    """Return the registered OntologyModule backing a guidance/meta-ontology alias, or None
    if unknown or inactive. Used where a caller needs the full module (entity AND connection
    type vocabulary), not just the entity-type subset — e.g. arch-import-guidance key
    validation.

    Falls back to treating ``meta_ontology`` as a literal registered module name for aliases
    outside ``_META_ONTOLOGY_ALIASES`` (e.g. ``"assurance"``, whose module class is a
    separate concept from the architecture-framework meta-ontology picker that dict serves —
    it is not itself a selectable meta-ontology, but it can still carry its own guidance).
    """
    module_name = _META_ONTOLOGY_ALIASES.get(meta_ontology, meta_ontology)
    return registry.find_ontology(module_name)
