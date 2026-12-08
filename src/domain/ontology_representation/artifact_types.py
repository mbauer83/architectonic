from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal, TypeAlias

from src.domain.repository.repo_scope import MountScope, infer_repo_scope

Domain: TypeAlias = str


@dataclass(frozen=True)
class RepoMount:
    root: Path
    scope: MountScope
    engagement_label: str


class DuplicateArtifactIdError(ValueError):
    pass


def infer_engagement_label(root: Path, *, scope: MountScope) -> str:
    if scope == "enterprise":
        return "enterprise"
    parts = root.parts
    if "engagements" in parts:
        idx = parts.index("engagements")
        if idx + 1 < len(parts):
            return parts[idx + 1]
    return ""


def infer_mount(root: Path) -> RepoMount:
    """Construct a mount from its resolved root."""
    scope = infer_repo_scope(root)
    return RepoMount(root=root, scope=scope, engagement_label=infer_engagement_label(root, scope=scope))


@dataclass(frozen=True)
class EntityRecord:
    artifact_id: str
    artifact_type: str
    name: str
    version: str
    status: str
    domain: Domain
    subdomain: str
    path: Path
    keywords: tuple[str, ...]
    extra: Mapping[str, object]
    content_text: str
    display_blocks: Mapping[str, str]
    display_label: str
    display_alias: str
    host_diagram_id: str | None = None
    """None for model entities; the owning diagram's artifact_id for diagram-only entities."""
    group: str = "uncategorized"
    specializations: tuple[str, ...] = ()
    """Every applied specialization slug, in declaration order. Canonical for resolution,
    rendering, and styling.

    A scalar ``specialization`` sat beside this holding the first element, kept consistent in
    ``__post_init__`` so a caller could set either. Two spellings of one fact is a standing
    invitation to disagree, and the reconciliation existed only to stop them — a consumer wanting
    the primary reads ``specializations[0]``, which says what it is taking."""
    attributes: Mapping[str, object] = field(default_factory=dict)
    """Typed values decoded from the entity's Properties table (the user-facing
    attribute surface). Distinct from `extra`, which carries frontmatter fields —
    attribute reads consult this first, then fall back to `extra`."""
    last_updated: str | None = None
    """The `last-updated` frontmatter stamp (UTC ISO-8601, e.g. 2026-07-24T09:15:00Z).
    None for records with no stamp — diagram-only entities and pre-migration repos that
    predate the field. Surfaced through the REST/MCP summaries as `last_updated`."""

    @property
    def type_and_specializations(self) -> frozenset[str]:
        """The names a presentation rule or an icon may apply to this entity by: its type and every
        applied specialization, so naming any one of them matches, not only the primary."""
        return frozenset({self.artifact_type, *self.specializations}) - {""}

    def __str__(self) -> str:
        return (
            f"[{self.artifact_id}] {self.name}  "
            f"({self.artifact_type} · {self.domain}/{self.subdomain} · "
            f"status={self.status})"
        )


@dataclass(frozen=True)
class ConnectionRecord:
    artifact_id: str
    source: str
    target: str
    conn_type: str
    version: str
    status: str
    path: Path
    extra: Mapping[str, object]
    content_text: str
    associated_entities: tuple[str, ...] = field(default_factory=tuple)
    src_multiplicity: str = ""
    tgt_multiplicity: str = ""
    group: str = "uncategorized"
    specializations: tuple[str, ...] = ()
    """Every applied connection specialization slug, in declaration order — see EntityRecord."""
    attributes: Mapping[str, object] = field(default_factory=dict)
    """Typed values from the connection's metadata block, excluding specialization."""
    last_updated: str | None = None
    """The owning outgoing file's `last-updated` stamp (UTC ISO-8601); None when absent.
    Every connection declared in one file shares it — the file is the unit that is written."""

    @property
    def type_and_specializations(self) -> frozenset[str]:
        """The names a presentation rule may apply to this connection by — see EntityRecord."""
        return frozenset({self.conn_type, *self.specializations}) - {""}

    @property
    def source_ids(self) -> list[str]:
        return [self.source]

    @property
    def target_ids(self) -> list[str]:
        return [self.target]

    def involves(self, entity_id: str) -> bool:
        return entity_id in self.source_ids or entity_id in self.target_ids

    def __str__(self) -> str:
        return f"[{self.artifact_id}]  {self.source} --{self.conn_type}--> {self.target}  (status={self.status})"


@dataclass(frozen=True)
class DiagramRecord:
    artifact_id: str
    artifact_type: str
    name: str
    diagram_type: str
    version: str
    status: str
    path: Path
    extra: Mapping[str, object]
    group: str = "uncategorized"
    last_updated: str | None = None
    """The `last-updated` frontmatter stamp (UTC ISO-8601); None when the file carries none."""

    def __str__(self) -> str:
        return f"[{self.artifact_id}] {self.name}  ({self.diagram_type} · status={self.status})"


@dataclass(frozen=True)
class DocumentRecord:
    artifact_id: str
    doc_type: str
    title: str
    status: str
    path: Path
    keywords: tuple[str, ...]
    sections: tuple[str, ...]  # heading text of ## sections, in order
    content_text: str
    extra: Mapping[str, object]  # frontmatter fields beyond standard ones
    searchable_text: str
    """The body as search indexes it: every search path reads this, never `content_text`. The whole
    body, except where the document's type holds part of it out of search (a stress analysis's test
    set while the analysis is a draft, `src.application.stress_analysis.searched_text`)."""
    group: str = "uncategorized"
    last_updated: str | None = None
    """The `last-updated` frontmatter stamp (UTC ISO-8601); None when the file carries none."""


def summary_from_document(rec: DocumentRecord) -> "ArtifactSummary":
    return ArtifactSummary(
        artifact_id=rec.artifact_id,
        artifact_type=rec.doc_type,
        name=rec.title,
        version=str(rec.extra.get("version", "")),
        status=rec.status,
        record_type="document",
        path=rec.path,
        group=rec.group,
        last_updated=rec.last_updated,
    )


STANDARD_DOCUMENT_FIELDS = frozenset(
    {
        "artifact-id",
        "artifact-type",
        "doc-type",
        "title",
        "status",
        "version",
        "last-updated",
        "keywords",
    }
)


#: How a note's address is composed from the scratchpad's and the note's own id. The same shape a
#: diagram already uses for the constructs it owns (`{diagram_id}#swimlane/sw-1`), because the
#: question is the same one: a searchable unit that has no file of its own.
NOTE_ADDRESS_INFIX = "#note/"


def scratchpad_note_id(scratchpad_id: str, note_id: str) -> str:
    """The address a note is findable at. Local ids are unique within their scratchpad only."""
    return f"{scratchpad_id}{NOTE_ADDRESS_INFIX}{note_id}"


@dataclass(frozen=True)
class ScratchpadNoteRecord:
    """One note on a scratchpad, as the index sees it.

    The only searchable unit whose text lives *inside* another artifact's file: a scratchpad is
    loaded, saved and versioned whole, but what someone searches for is a thought, and a thought is
    a note. So the note is the record and the scratchpad is its container — `path` is the
    scratchpad's file, and `artifact_id` is composed rather than stored.

    A note is deliberately *thinner* than an entity. It has no version of its own, no keywords, and
    a type only if someone has decided one — which is the whole point of the feature, and the reason
    `score_scratchpad_note` weighs it below everything a person committed to.
    """

    artifact_id: str
    scratchpad_id: str
    scratchpad_name: str
    note_id: str
    title: str
    body: str
    #: Empty until decided. A note that has reached only its domain has still decided something.
    element_type: str
    domain: str
    area: str
    status: str
    path: Path
    group: str = "uncategorized"
    last_updated: str | None = None

    def __str__(self) -> str:
        return f"[{self.artifact_id}] {self.title}  (note on {self.scratchpad_name})"


@dataclass(frozen=True)
class ScratchpadRecord:
    """One scratchpad, as the index sees it — the container, not its contents.

    Its notes are indexed separately and answer a different question. A note is a thought; a pad is
    the place someone did their thinking, with a name they chose and a description they wrote. Asking
    for the pad and receiving one of its notes is the wrong answer 0.7.1 removed, and asking for the
    pad and receiving nothing is what it left behind.

    **A pad outlives its notes.** A note stops being searchable once it holds a model reference — the
    model then has an artifact standing for the same thought — so a pad whose thinking has all been
    lifted has no searchable notes at all, and this record is the only trace that the thinking
    happened. That is the case a note-only index cannot answer, and the reason this kind exists.

    Thinner than an entity, and deliberately: no keywords, no domain, no subdomain. A pad is
    preliminary by definition, which is also why it is subordinate on similarity — though not when
    someone types its name.
    """

    artifact_id: str
    name: str
    description: str
    version: str
    status: str
    meta_ontology: str
    path: Path
    group: str = "uncategorized"
    last_updated: str | None = None
    #: The model content this pad's notes point at.
    #:
    #: On the *pad* rather than on its notes, because the pad is what a reader navigates to and because
    #: a bound note is not a note record at all: a note stops being searchable once it holds a model
    #: reference, so the references would be lost with exactly the notes that carry them.
    references: frozenset[str] = frozenset()

    def __str__(self) -> str:
        return f"[{self.artifact_id}] {self.name}  (scratchpad)"


# ── The searchable-kind vocabulary ───────────────────────────────────────────
# Declared in `src/domain/search_records.py` and re-exported here, so no call site had to move when
# it left. The edge runs one way only — that module names nothing here — because these two naming
# each other is refused by `test_no_type_checking_import_cycles`, even under `TYPE_CHECKING`.
#
# `SearchHit` and `SearchResult` stay: a hit's `record` union names the five record classes declared
# above, so they belong on this side of that edge.
from src.domain.search_records import ALL_SEARCHABLE_KINDS as ALL_SEARCHABLE_KINDS  # noqa: E402
from src.domain.search_records import KIND_TO_RECORD_TYPE as KIND_TO_RECORD_TYPE  # noqa: E402
from src.domain.search_records import RECORD_TYPE_TO_KIND as RECORD_TYPE_TO_KIND  # noqa: E402
from src.domain.search_records import SUBORDINATE_RECORD_ORDER as SUBORDINATE_RECORD_ORDER  # noqa: E402
from src.domain.search_records import SUBORDINATE_RECORD_TYPES as SUBORDINATE_RECORD_TYPES  # noqa: E402
from src.domain.search_records import CandidateArchitectureSearchRecord  # noqa: E402
from src.domain.search_records import RecordType as RecordType  # noqa: E402
from src.domain.search_records import SearchableKind as SearchableKind  # noqa: E402
from src.domain.search_records import SemanticSearchProvider as SemanticSearchProvider  # noqa: E402
from src.domain.search_records import record_title as record_title  # noqa: E402


@dataclass
class SearchHit:
    score: float
    record_type: RecordType
    record: (
        EntityRecord | ConnectionRecord | DiagramRecord | DocumentRecord | ScratchpadRecord | ScratchpadNoteRecord
        | CandidateArchitectureSearchRecord
    )

    def __str__(self) -> str:
        return f"  score={self.score:.3f}  {self.record}"


@dataclass
class SearchResult:
    query: str
    hits: list[SearchHit] = field(default_factory=list)

    def __str__(self) -> str:
        if not self.hits:
            return f"No results for '{self.query}'"
        lines = [f"Search results for '{self.query}' ({len(self.hits)} hits):"]
        for hit in self.hits:
            lines.append(str(hit))
        return "\n".join(lines)


@dataclass(frozen=True)
class ArtifactSummary:
    artifact_id: str
    artifact_type: str
    name: str
    version: str
    status: str
    record_type: Literal["entity", "connection", "diagram", "document"]
    path: Path
    host_diagram_id: str | None = None
    """None for model entities; the owning diagram's artifact_id for diagram-only entities.

    When present, this entity exists only within that diagram's diagram-entities frontmatter.
    It has no standalone file. The ``path`` field points to the diagram file, not an entity
    file. To author or edit this entity, open the owning diagram.
    """
    group: str = "uncategorized"
    last_updated: str | None = None
    """When the artifact was last written, as ``YYYY-MM-DDTHH:MM:SSZ`` (UTC); None for
    artifacts with no stamp. Lexical order equals chronological order, so callers may sort
    on the raw string."""

    def __str__(self) -> str:
        label = f" {self.name}" if self.name else ""
        scope = f" [diagram-only:{self.host_diagram_id}]" if self.host_diagram_id else ""
        return f"[{self.artifact_id}]{label}  ({self.artifact_type} · {self.record_type} · status={self.status}){scope}"


def summary_from_entity(rec: EntityRecord) -> ArtifactSummary:
    return ArtifactSummary(
        artifact_id=rec.artifact_id,
        artifact_type=rec.artifact_type,
        name=rec.name,
        version=rec.version,
        status=rec.status,
        record_type="entity",
        path=rec.path,
        host_diagram_id=rec.host_diagram_id,
        group=rec.group,
        last_updated=rec.last_updated,
    )


def summary_from_connection(rec: ConnectionRecord) -> ArtifactSummary:
    return ArtifactSummary(
        artifact_id=rec.artifact_id,
        artifact_type="connection",
        name="",
        version=rec.version,
        status=rec.status,
        record_type="connection",
        path=rec.path,
        group=rec.group,
        last_updated=rec.last_updated,
    )


def summary_from_diagram(rec: DiagramRecord) -> ArtifactSummary:
    return ArtifactSummary(
        artifact_id=rec.artifact_id,
        artifact_type=rec.artifact_type,
        name=rec.name,
        version=rec.version,
        status=rec.status,
        record_type="diagram",
        path=rec.path,
        group=rec.group,
        last_updated=rec.last_updated,
    )


STANDARD_ENTITY_FIELDS = frozenset(
    {
        "artifact-id",
        "artifact-type",
        "name",
        "version",
        "status",
        "last-updated",
        "keywords",
        "specialization",
    }
)

STANDARD_OUTGOING_FIELDS = frozenset(
    {
        "source-entity",
        "version",
        "status",
        "last-updated",
    }
)

STANDARD_DIAGRAM_FIELDS = frozenset(
    {
        "artifact-id",
        "artifact-type",
        "name",
        "diagram-type",
        "version",
        "status",
        "last-updated",
        "keywords",
    }
)
