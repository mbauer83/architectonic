"""The ontology, handed to the pure link verifier.

`domain.scratchpad.link_verdict` decides *what a verdict is* and loads nothing to do it. This is
the other half: it reaches into the module registry once and hands over three plain callables. The
seam exists so the many verdict cases stay testable without a registry, and so the scratchpad never
grows its own opinion about what the ontology permits — it asks.

The two tiers come from the ontology's own `classification_levels` (B3): the level with
`keys_relationships` is what `permits` consults, and a level with `narrows_relationships` is what
`narrows` does. A meta-ontology declaring no narrowing tier simply gets no `narrows`, and the
verdicts collapse to one tier without a special case anywhere.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Literal

from src.application.entity_type_predicates import INTERNAL_ELEMENT_CLASS
from src.application.modeling.relationship_refusal import refusal_sentence, unpermitted_relationship
from src.application.scratchpad.note_attributes import (
    AttributeSchemaSource,
    attribute_findings,
    free_attribute_schema,
)
from src.domain.modules.catalogs import ConnectionSemanticsImpl
from src.domain.modules.module_catalog import ModuleCatalog
from src.domain.modules.module_registry import ModuleRegistry
from src.domain.modules.module_types import ElementClassName
from src.domain.ontology_representation.classification_levels import (
    DERIVED_DEFAULT_LEVELS,
    ClassificationLevel,
    classification_levels_for,
)
from src.domain.ontology_representation.ontology_protocol import OntologyModule
from src.domain.ontology_representation.specializations import specialization_narrows
from src.domain.scratchpad import (
    Endpoint,
    LevelOption,
    Link,
    LinkVerdict,
    Note,
    Scratchpad,
    TypingOptions,
    area_narrowing,
    note_verdict,
    verify_link,
)


@dataclass(frozen=True, slots=True)
class OntologyView:
    """Everything the scratchpad asks of a meta-ontology, and nothing more."""

    name: str
    levels: tuple[ClassificationLevel, ...]
    entity_types: tuple[str, ...]
    connection_types: tuple[str, ...]


def ontology_view(registry: ModuleRegistry, meta_ontology: str) -> OntologyView:
    """The slice of one registered ontology the scratchpad needs.

    `meta_ontology` is the scratchpad's own declaration; an unknown one is an empty view rather
    than an exception, because a scratchpad naming a vocabulary this workspace does not have is
    still readable — it simply cannot verify anything, which is what `unverified` already means.
    """
    module = _module_for(registry, meta_ontology)
    if module is None:
        return OntologyView(name=meta_ontology, levels=(), entity_types=(), connection_types=())
    return OntologyView(
        name=meta_ontology,
        levels=classification_levels_for(module),
        entity_types=tuple(sorted(str(name) for name in module.entity_types)),
        connection_types=tuple(sorted(str(name) for name in module.connection_types)),
    )


def _module_for(registry: ModuleRegistry, meta_ontology: str) -> OntologyModule | None:
    modules = registry.all_ontologies()
    return modules.get(meta_ontology) or _by_alias(modules, meta_ontology)


def _by_alias(modules: Mapping[str, OntologyModule], meta_ontology: str) -> OntologyModule | None:
    """`archimate-4` in a scratchpad, `archimate-4-0` in the registry.

    A scratchpad names its meta-ontology in the form a person would write, and the registry keys on
    the module's own name. Matching on the shared prefix keeps one spelling from being a silent
    "this ontology does not exist".
    """
    normalized = meta_ontology.replace("_", "-").rstrip("-")
    for name, module in modules.items():
        candidate = str(name).replace("_", "-")
        if candidate == normalized or candidate.startswith(f"{normalized}-"):
            return module
    return None


def ontology_domains(registry: ModuleRegistry, meta_ontology: str) -> dict[str, str]:
    """Entity type → its domain, read off `hierarchy[0]` rather than from a table beside it."""
    module = _module_for(registry, meta_ontology)
    return _domains_by_type(module) if module is not None else {}


def types_in_domains(
    registry: ModuleRegistry, meta_ontology: str, domains: Sequence[str]
) -> tuple[str, ...]:
    """Every entity type whose domain is one of *domains*, in the ontology's own order.

    A frame narrows by naming domains, and this is where that declaration becomes the list a picker
    and a search are scoped to. Derived on every read rather than frozen into the file, so a frame
    keeps offering what the ontology currently has — which is the whole reason the declaration names
    a domain instead of a list of types.
    """
    module = _module_for(registry, meta_ontology)
    if module is None or not domains:
        return ()
    wanted = {str(domain) for domain in domains}
    return tuple(
        str(name)
        for name, info in module.entity_types.items()
        if info.hierarchy and str(info.hierarchy[0]) in wanted
    )


def classification_levels_of(
    registry: ModuleRegistry, meta_ontology: str
) -> tuple[ClassificationLevel, ...]:
    """The levels a scratchpad's notes are refined through — its meta-ontology's own.

    A vocabulary this workspace does not have gets the derived default, the ladder a module gets by
    declaring nothing: the scratchpad stays readable and its notes keep meaning what they said.
    """
    module = _module_for(registry, meta_ontology)
    return classification_levels_for(module) if module is not None else DERIVED_DEFAULT_LEVELS


def typing_options(registry: ModuleRegistry, meta_ontology: str) -> tuple[TypingOptions, ...]:
    """What a note may be narrowed to, level by level, in the order the ontology declares.

    The one place the picker's contents are decided. Each option names the value of the level above
    that allows it — a type its domain, a specialization its type — so a client offers at each
    level what the level above allows without knowing what either level is called.
    """
    module = _module_for(registry, meta_ontology)
    if module is None:
        return ()
    levels = classification_levels_for(module)
    return tuple(
        TypingOptions(level=level, options=_options_at(module, level, levels)) for level in levels
    )


def _options_at(
    module: OntologyModule, level: ClassificationLevel, levels: Sequence[ClassificationLevel]
) -> tuple[LevelOption, ...]:
    above = _source_above(level, levels)
    # A type the module manages for itself is never something a person decides a note is.
    internal = module.entity_types_with_class(ElementClassName(INTERNAL_ELEMENT_CLASS))
    offered = [str(name) for name in module.entity_types if name not in internal]
    domains = _domains_by_type(module)
    match level.source:
        case "hierarchy":
            return tuple(
                LevelOption(value=domain)
                for domain in dict.fromkeys(domains[name] for name in offered if name in domains)
            )
        case "type":
            return tuple(
                LevelOption(value=name, within=domains.get(name, "") if above == "hierarchy" else "")
                for name in offered
            )
        case "specializations":
            return tuple(
                LevelOption(value=entry.slug, within=entry.parent_type if above == "type" else "")
                for entry in module.specialization_catalog.entries
                if entry.concept_kind == "entity" and entry.parent_type in offered
            )


def _source_above(level: ClassificationLevel, levels: Sequence[ClassificationLevel]) -> str:
    """Where the level declared immediately above this one takes its values from, if there is one."""
    position = list(levels).index(level)
    return levels[position - 1].source if position else ""


def _domains_by_type(module: OntologyModule) -> dict[str, str]:
    return {
        str(name): str(info.hierarchy[0])
        for name, info in module.entity_types.items()
        if info.hierarchy
    }


def verdict_for(
    registry: ModuleRegistry,
    *,
    meta_ontology: str,
    source: Endpoint,
    target: Endpoint,
    connection_type: str | None,
) -> LinkVerdict:
    """Verify one drawn link against the scratchpad's meta-ontology."""
    return _link_verifier(registry, meta_ontology)(source, target, connection_type)


def _link_verifier(
    registry: ModuleRegistry, meta_ontology: str
) -> Callable[[Endpoint, Endpoint, str | None], LinkVerdict]:
    """The verdict of a link under one meta-ontology, with what it asks built once.

    Whether a relationship may run, and the sentence refusing it, are the connection catalogue's and
    `relationship_refusal`'s: the ones the write of a connection asks. A scratchpad is verified against
    the ontology it names and no other, so the catalogue is built over that one module.
    """
    module = _module_for(registry, meta_ontology)
    if module is None:
        return lambda source, target, connection_type: verify_link(
            source, target, connection_type=connection_type,
            refusal=lambda source_type, conn, target_type: refusal_sentence(conn, source_type, target_type, ()),
            permitted_types=lambda *_: (),
        )
    connections = ConnectionSemanticsImpl(ModuleCatalog({module.name: module}, {}))
    narrows = _narrowing_probe(module)

    def refusal(source_type: str, conn: str, target_type: str) -> str | None:
        return unpermitted_relationship(connections, conn, source_type, target_type)

    return lambda source, target, connection_type: verify_link(
        source, target, connection_type=connection_type,
        refusal=refusal, permitted_types=connections.permissible_connection_types, narrows=narrows,
    )


def _narrowing_probe(
    module: OntologyModule,
) -> Callable[[str, str, str, str], str | None] | None:
    """Ask a specialization whether it restricts this triple, returning the slug that did.

    Returns `None` when the ontology declares no narrowing level: the tier is optional, and a
    meta-ontology without one should produce one-tier verdicts rather than a stubbed second tier.
    """
    levels = classification_levels_for(module)
    if not any(level.narrows_relationships for level in levels):
        return None
    catalog = module.specialization_catalog

    def narrows(slug: str, conn: str, source_type: str, target_type: str) -> str | None:
        # A slug may specialize either end's entity type or the connection type; whichever declares
        # it is the one whose restrictions apply.
        probes: tuple[tuple[Literal["entity", "connection"], str], ...] = (
            ("entity", source_type), ("entity", target_type), ("connection", conn),
        )
        for concept, parent in probes:
            info = catalog.get(concept, parent, slug)
            if info is not None and specialization_narrows(
                info, conn_type=conn, source_type=source_type, target_type=target_type
            ):
                return slug
        return None

    return narrows


def verdict_source(registry: ModuleRegistry, scratchpad: Scratchpad) -> Callable[[Link], LinkVerdict]:
    """The verdict of each link of one scratchpad, built from the registry once.

    One source for the read and for the lift preflight, so the plan cannot disagree with what the
    person is looking at.
    """
    endpoints = {
        note.id: Endpoint(
            destination=note.destination,
            element_type=note.element_type,
            specialization=note.specialization,
            document_type=note.document_type,
        )
        for note in scratchpad.notes
    }

    verify = _link_verifier(registry, scratchpad.meta_ontology)

    def verdict_of(link: Link) -> LinkVerdict:
        source, target = endpoints.get(link.source, Endpoint()), endpoints.get(link.target, Endpoint())
        return verify(source, target, link.connection_type)

    return verdict_of


def note_verdict_source(
    registry: ModuleRegistry,
    scratchpad: Scratchpad,
    attribute_schema: AttributeSchemaSource = free_attribute_schema,
) -> Callable[[Note], LinkVerdict]:
    """The verdict of each note of one scratchpad — the same source for the read and the lift.

    A note is judged against the area it sits in, and its attributes against the schema of what it
    has become. An area narrows and never refuses, so what comes back from it is a warning: the
    type is one the meta-ontology declares, and the area is a scope someone configured over it. An
    attribute may block — where the write of the entity would itself refuse the value.
    """
    domains = ontology_domains(registry, scratchpad.meta_ontology)
    levels = classification_levels_of(registry, scratchpad.meta_ontology)
    areas = {area.id: area for area in scratchpad.areas}

    def verdict_of(note: Note) -> LinkVerdict:
        narrowing = area_narrowing(
            note, areas.get(scratchpad.area_of(note.id)), domain_of=domains.get
        )
        return note_verdict([
            *([narrowing] if narrowing else []),
            *attribute_findings(note, levels, attribute_schema),
        ])

    return verdict_of
