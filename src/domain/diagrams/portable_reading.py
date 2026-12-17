"""What a portable diagram file holds beside its picture, and which diagrams may become one.

A portable file is one diagram leaving the product as a single HTML file that reads without a backend: the
picture, and the reader that walks what a selection reaches along the relations the picture draws. Once
written it leaves every control the product has, so what goes into it is decided here, in one place each:

* **Which diagrams.** An explicit allow-list of architecture diagram types. It is named rather than derived
  from a type's `module_class`, because that defaults to "architecture" and the confidentiality test beside it
  answers "not assurance" when the module registry cannot be built: both fail open, and a file cannot be
  recalled. A type the list does not name is refused, whatever the registry says about it. A type whose
  `diagram-entities` hold more than its picture draws is named on a second list, and leaves only with its
  module's statement of what the picture draws (`PortableContents`): a module that states none is refused.
* **Which attributes.** The element's stored attributes, through `exported_attributes`. Derived security
  attributes exist only while a viewpoint is evaluated and are never stored, so they never reach it; when
  redacted attribute profiles exist, that function is where they apply.
* **Which body.** The element's stored body, through `exported_content`: what the diagram page's sidebar
  shows of a selection, without the Properties table its attributes already show.
* **Which correspondences.** What a drawn element is bound to, each with the bound element as the reader's
  scope resolves it; one the exporter may not read is left out whole.
* **Which relations.** Only those the picture draws. The live reader also lists what the model relates and
  the diagram leaves out, and what it derives; both need the model, and the file says it has neither.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass

from src.domain.diagrams.portable_contents import PortableContents
from src.domain.diagrams.relation_ends import EndQualifier, end_qualifiers
from src.domain.repository.properties_section import without_properties

#: The views a portable file may be made of as they are stored: ArchiMate views and C4 views, which draw model
#: elements and relations and carry nothing in their `diagram-entities` but what they draw. Assurance types,
#: GSN (which may be classified) and matrices (no drawing) are on neither list.
PORTABLE_VIEW_TYPES: frozenset[str] = frozenset({
    "archimate-motivation",
    "archimate-strategy",
    "archimate-business",
    "archimate-application",
    "archimate-technology",
    "archimate-implementation",
    "archimate-layered",
    "c4-system-landscape",
    "c4-system-context",
    "c4-container",
    "c4-component",
    "c4-deployment",
})

#: The types whose `diagram-entities` hold more than their picture draws: each leaves only through its
#: module's statement of what the picture draws, and is refused where the module states none.
STATED_PORTABLE_TYPES: frozenset[str] = frozenset({"sequence", "activity", "datatype"})

#: Every type a portable file may be made of.
PORTABLE_DIAGRAM_TYPES: frozenset[str] = PORTABLE_VIEW_TYPES | STATED_PORTABLE_TYPES

#: What the file tells its reader about reach, wherever the reach is shown.
DRAWN_RELATIONS_ONLY = "Reach follows only the relations drawn here; the model may hold more."


def is_portable(diagram_type: str | None, statement: PortableContents | None) -> bool:
    """Whether a diagram of *diagram_type*, whose module states *statement*, may leave as a portable file."""
    return diagram_type in PORTABLE_VIEW_TYPES or (diagram_type in STATED_PORTABLE_TYPES and statement is not None)


def exported_attributes(stored: Mapping[str, object]) -> dict[str, str]:
    """The attributes of an element that a portable file carries, each as the text it is shown as.

    The one place deciding what of an element's attributes leaves. Today that is every stored attribute
    with a value; a redacted attribute profile, once there is one, is applied here.
    """
    return {name: _shown(value) for name, value in stored.items() if value is not None and value != ""}


def exported_metadata(
    declared: Iterable[tuple[str, str]], stored: Mapping[str, object],
) -> tuple[PortableMetadata, ...]:
    """The *declared* (field, control) pairs with what *stored* holds for each, in the declaration's order.

    The one place deciding which of an item's own fields leave, as `exported_attributes` is for attributes: only
    declared ones, and each only as text, a flag or a list of text; any other value leaves nothing.
    """
    def value_of(raw: object) -> str | bool | tuple[str, ...] | None:
        match raw:
            case bool() | str():
                return raw
            case int() | float():
                return str(raw)
            case list() | tuple():
                return tuple(item for item in raw if isinstance(item, str))
            case _:
                return None

    return tuple(
        PortableMetadata(field=name, control=control, value=value)
        for name, control in declared
        if (value := value_of(stored.get(name))) is not None
    )


def exported_content(stored: str) -> str:
    """The body of an element that a portable file carries: its stored body, less the Properties table.

    The one place deciding what of an element's body leaves, as `exported_attributes` is for its attributes.
    """
    return without_properties(stored).strip()


def _shown(value: object) -> str:
    match value:
        case bool():
            return "yes" if value else "no"
        case list() | tuple():
            return ", ".join(_shown(item) for item in value)
        case _:
            return str(value)


@dataclass(frozen=True, slots=True)
class PortableElement:
    """A drawn element, as the file's reader names it and as the picture's mapping finds it."""

    artifact_id: str
    name: str
    artifact_type: str
    summary: str
    attributes: Mapping[str, str]
    #: How the picture names the element, which the reader's mapping matches.
    display_alias: str
    status: str = ""
    domain: str = ""
    #: Its stored body as `exported_content` lets it leave.
    content: str = ""
    correspondences: tuple[PortableCorrespondence, ...] = ()
    #: The descriptive metadata its diagram type declares for it, which the page shows in place of a body.
    metadata: tuple[PortableMetadata, ...] = ()


@dataclass(frozen=True, slots=True)
class PortableMetadata:
    """One declared metadata field of a diagram's own item and its stored value; the reader words both as the page.

    *control* is the declaration's (`EditableMetadataField.control`), which says how the value reads: tags as a list,
    a flag as yes or nothing, anything else as text.
    """

    field: str
    control: str
    value: str | bool | tuple[str, ...]


@dataclass(frozen=True, slots=True)
class PortableCorrespondence:
    """What a drawn element says it is in the model: the kind of the claim, and the element it is made of."""

    kind: str
    element: PortableElement


@dataclass(frozen=True, slots=True)
class PortableRelation:
    """A drawn relation, as the reach walks it, as the picture's mapping finds it, and as a selection shows it.

    What a selection shows — its ends by name, its description, the label the diagram states for it, and what a
    relation the diagram holds states on its line: its label, the multiplicity and role at each end, and for a
    data-type relation its note, where it is navigable and the qualifiers at each end — are
    the fields of the row the diagram page shows a selected relation from, under the names that row serves
    them by (`picture_context.drawn_relations`). Empty where the row states none.
    """

    artifact_id: str
    source: str
    target: str
    conn_type: str
    directed: bool
    source_alias: str
    target_alias: str
    source_name: str
    target_name: str
    content_text: str
    edge_label_override: str | None
    label: str = ""
    src_multiplicity: str = ""
    tgt_multiplicity: str = ""
    src_role: str = ""
    tgt_role: str = ""
    note: str = ""
    src_navigable: bool = False
    tgt_navigable: bool = False
    src_qualifiers: tuple[EndQualifier, ...] = ()
    tgt_qualifiers: tuple[EndQualifier, ...] = ()


#: The words a row states on a relation's line, carried as they are, or empty.
_LINE_WORDS = ("label", "src_multiplicity", "tgt_multiplicity", "src_role", "tgt_role", "note")


def drawn_relation(row: Mapping[str, object], *, directed: bool) -> PortableRelation:
    """The relation the page's row *row* stands for, as a portable file carries it."""
    label = row.get("edge_label_override")
    return PortableRelation(
        artifact_id=str(row["artifact_id"]), source=str(row["source"]), target=str(row["target"]),
        conn_type=str(row["conn_type"]), directed=directed,
        source_alias=str(row["source_alias"]), target_alias=str(row["target_alias"]),
        source_name=str(row.get("source_name") or ""), target_name=str(row.get("target_name") or ""),
        content_text=str(row.get("content_text") or ""), edge_label_override=None if label is None else str(label),
        **{name: str(row.get(name) or "") for name in _LINE_WORDS},
        src_navigable=row.get("src_navigable") is True, tgt_navigable=row.get("tgt_navigable") is True,
        src_qualifiers=end_qualifiers(row.get("src_qualifiers")),
        tgt_qualifiers=end_qualifiers(row.get("tgt_qualifiers")),
    )


@dataclass(frozen=True, slots=True)
class PortableStamp:
    """When, where from and by which product a portable file was made, and where that is on record.

    Shown at the foot of the file and stated again in its metadata. The exporter is named by display name
    only, never by login, address or id, and only where the deployment names exporters and has accounts.
    """

    #: UTC ISO-8601.
    exported_at: str
    #: The repository the diagram was exported from, by the name the deployment serves it under.
    source: str
    product_version: str
    exported_by: str | None
    #: The decision-log entry recording the export; None where no log keeps one (a single-user installation).
    decision_entry: str | None


def stamp_line(stamp: PortableStamp) -> str:
    """The stamp as the foot of the file reads it."""
    by = f"by {stamp.exported_by}, " if stamp.exported_by else ""
    return f"Exported {by}{stamp.exported_at} from {stamp.source}, version {stamp.product_version}."


@dataclass(frozen=True, slots=True)
class PortableReading:
    """Everything a portable file holds beside its picture."""

    diagram_id: str
    diagram_name: str
    diagram_type: str
    #: The classification the diagram states, shown as its handling marking; None where it states none.
    classification: str | None
    #: When, where from and by which product the file was made.
    stamp: PortableStamp
    elements: tuple[PortableElement, ...]
    relations: tuple[PortableRelation, ...]
    #: The diagram's own statement of what it draws, as the picture's mapping reads it.
    diagram_entities: Mapping[str, object]
    #: What reading the diagram's type offers, as every surface serves it (`served_reading`): what a reach
    #: follows and whether flow is shown. None where the type offers none.
    reading: Mapping[str, object] | None
