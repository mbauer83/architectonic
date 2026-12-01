"""What authoring guidance answers when it is asked about nothing in particular: an index of the types.

The guidance for every entity type at once was close to 400 KB, two thirds of it the permitted
connection matrix — every type against every type, per relation — and grew with each module loaded.
Nobody read it whole: the GUI always names a type or a domain, and an agent reading it spent its
context on a matrix it could not use. Unasked, the answer names what can be asked about — each
entity type with its prefix, domain and classes, and the names of the connection and diagram types —
and the guidance for any of them is read by naming it.
"""

from __future__ import annotations

from src.domain.modules.module_registry import ModuleRegistry


def type_index(registry: ModuleRegistry) -> dict[str, object]:
    """The authorable entity types, the connection types and the diagram types, by name.

    Internal entity types — produced by promotion, never authored — are left out, as the guidance
    itself leaves them out.
    """
    entity_types = sorted(
        (info for info in registry.all_entity_types().values() if not info.internal),
        key=lambda info: (info.hierarchy[0] if info.hierarchy else "", info.artifact_type),
    )
    return {
        "type_index": {
            "entity_types": [
                {
                    "name": info.artifact_type,
                    "prefix": info.prefix,
                    "domain": info.hierarchy[0] if info.hierarchy else "",
                    "classes": list(info.classes),
                }
                for info in entity_types
            ],
            "connection_types": sorted(str(name) for name in registry.all_connection_types()),
            "diagram_types": sorted(registry.all_diagram_types()),
        },
    }
