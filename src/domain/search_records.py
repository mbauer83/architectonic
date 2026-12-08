"""The search vocabulary: which kinds are searchable, in what order, and what a record is called.

Its own module rather than a section of `ontology_representation/artifact_types.py`, for two reasons
that point the same way.

**Altitude.** The record types are the ontology's — an entity, a connection, a diagram, a document, a
note. Which of them *search* offers, how they rank against one another, and which field of each one a
reader would call its title are questions about the search surface, not about the ontology.

**Size.** `artifact_types.py` stood at 396 lines against the coding standard's 350-line hard limit,
and two cycles of this release add to it.

**What is deliberately *not* here: `SearchHit` and `SearchResult`.** A hit names the five record
classes in its `record` union, so a module holding it would have to name `artifact_types` — and
`artifact_types` re-exports this module's names, so the two would name each other. That is refused by
`tests/architecture/test_no_type_checking_import_cycles.py` even under `TYPE_CHECKING`, on the ground
that a type checker then has to guess which side to resolve first, and the gate's own remedy is to
keep in the shared module only what can be imported downward. Nothing here needs a record class:
the kinds are strings, the order is strings, and the title accessor probes attributes.

**The title accessor probes attributes rather than matching types.** Not laziness — a type-matching
chain would put every record kind's name into a module whose purpose is to answer one question
generically, and it is what lets the search use case's tier predicate name no kind at all.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from enum import IntEnum
from types import MappingProxyType
from typing import Literal, NamedTuple, Protocol, TypeAlias, runtime_checkable

# ── The searchable-kind vocabulary, in one place ─────────────────────────────
# Two spellings of the same list, and they have to agree: `RecordType` is the discriminator on an
# individual hit, `SearchableKind` the member of the include-set that gates which kinds participate.
# Both were previously restated in `application/artifacts/_search.py`, in `artifacts/repository.py`,
# on `SearchHit` below and in the REST contract — four copies of one vocabulary, which is how a fifth
# kind becomes a hunt rather than an edit.
RecordType: TypeAlias = Literal[
    "entity", "connection", "diagram", "document", "scratchpad", "scratchpad-note", "candidate-architecture"
]
SearchableKind: TypeAlias = Literal[
    "entities", "connections", "diagrams", "documents", "scratchpads", "scratchpad-notes", "candidate-architectures"
]

#: Kind → the record type its hits carry. The plural is what a caller asks for; the singular is what
#: it gets back. Typed `str` → `str` rather than Literal → Literal because every caller looks a
#: *runtime* value up in it — an FTS row's `record_type` column, a request's `include_` flag — and a
#: narrower key type only moves the narrowing to the call site.
KIND_TO_RECORD_TYPE: Mapping[str, str] = MappingProxyType(
    {
        "entities": "entity",
        "connections": "connection",
        "diagrams": "diagram",
        "documents": "document",
        "candidate-architectures": "candidate-architecture",
        "scratchpads": "scratchpad",
        "scratchpad-notes": "scratchpad-note",
    }
)
RECORD_TYPE_TO_KIND: Mapping[str, str] = MappingProxyType(
    {record_type: kind for kind, record_type in KIND_TO_RECORD_TYPE.items()}
)
ALL_SEARCHABLE_KINDS: frozenset[str] = frozenset(KIND_TO_RECORD_TYPE)
INDEXED_SEARCHABLE_KINDS: frozenset[str] = ALL_SEARCHABLE_KINDS - {"candidate-architectures"}
#: Kinds whose records carry no type: a pad, a note and a candidate are each only their kind. A type
#: filter has nothing to match in them, so naming a type leaves every one of them out — as a type of
#: one kind leaves another kind out of the listing.
UNTYPED_SEARCHABLE_KINDS: frozenset[str] = frozenset({"scratchpads", "scratchpad-notes", "candidate-architectures"})


@dataclass(frozen=True, slots=True)
class CandidateArchitectureSearchRecord:
    """The candidate's searchable prose and the identity and state needed to open it."""

    artifact_id: str
    name: str
    description: str
    rationale: str
    status: str
    last_updated: None = None


CandidateSearchSource: TypeAlias = Callable[[], Sequence[CandidateArchitectureSearchRecord]]


#: Kinds that must never outrank the others on similarity alone, **in the order they are drawn**.
#:
#: A sequence rather than a set, and that is the point: a note is a half-formed thought and an entity
#: is a commitment, so a scratchpad can never push model content down a result list — the condition
#: the feature was allowed into the index under. A *set* could say which kinds are held back but not
#: which of them comes first, and one subordinate kind was all that ever needed saying. A second one
#: needs an order, and inventing that order at each reader is how two readers come to disagree.
#:
#: Everything not named here takes part in the round-robin; these are appended after it, in this
#: order, subject to the floor that keeps them from being starved out of the window entirely.
#: A pad before its notes: a pad has a name someone chose and a description someone wrote, and a note
#: may have neither a decided type nor a domain. Container first, then its contents — which is also how
#: a reader reads the pair. Viewpoints belong after both when they become a searchable kind; they are
#: not one today, so the position is recorded here rather than entered as a member nothing produces.
SUBORDINATE_RECORD_ORDER: tuple[str, ...] = ("scratchpad", "scratchpad-note")

#: Membership, derived rather than restated. Kept because the predicate reads better than a scan at
#: the three call sites that ask it, and derived because a second literal is a second declaration.
SUBORDINATE_RECORD_TYPES: frozenset[str] = frozenset(SUBORDINATE_RECORD_ORDER)

#: Every record type, in the order a reader should meet them: declaration order for the kinds that
#: take part in the round-robin, then the subordinate kinds in theirs.
#:
#: One declaration, and the combined index's merge order derives from it rather than restating it —
#: a hand-kept second list is what once named four of the five kinds, so every note row was dropped
#: whenever two repository roots were merged, which is every search the backend serves.
#:
#: It is also the kind order *within* a search tier. A tier's members are equal on the only thing
#: the tier asserts — the reader typed this title — so ordering the kinds by their top score would
#: rank equals on an axis the tiering exists to stop relying on.
RECORD_TYPE_ORDER: tuple[str, ...] = (
    *(rt for rt in KIND_TO_RECORD_TYPE.values() if rt not in SUBORDINATE_RECORD_TYPES),
    *SUBORDINATE_RECORD_ORDER,
)


@dataclass(frozen=True, slots=True)
class SearchCandidate:
    """One thing a retriever found, identified the way search identifies everything else.

    `(record_type, artifact_id)` and not a bare id, because that pair is what search deduplicates on
    (`artifacts/_search.py`) — two records of different kinds can share a textual id, and fusing bare
    strings would collapse them into one and let a hit past the caller's kind and visibility policy.

    Deliberately carries no score. A candidate is *what* a retriever found; how strongly is that
    retriever's own scale, and the whole reason fusion is rank-based is that those scales do not
    compare. A candidate that carried a score would invite someone to compare two.
    """

    record_type: RecordType
    artifact_id: str


class TitleAdmission(IntEnum):
    """How strongly a keyword row's title matches what was typed, as the index can tell it.

    The order rows are admitted to a kind's window in, strongest first. Coarser than the ranking's
    tiers (`application/artifacts/title_match.py`), which are decided again over the admitted rows:
    the index can say whether a title *begins* with the typed words, or merely has a word beginning
    with each, and those two are what decide whether a title survives the cut at all.
    """

    NONE = 0
    EVERY_WORD = 1
    BEGINNING = 2


class KeywordRow(NamedTuple):
    """One record the keyword index matched, and how its title matched.

    `title` travels with the row because the per-kind window is cut more than once — by the index
    answering the query, and again where two repositories' answers are merged — and every cut must
    keep a title the reader is typing ahead of records that merely mention the words. Re-cutting on
    `score` alone dropped exactly those rows: bm25 favours a body that repeats a common word over a
    title that contains it once.
    """

    artifact_id: str
    record_type: str
    score: float
    title: TitleAdmission


@runtime_checkable
class SemanticSearchProvider(Protocol):
    """A retriever that answers by meaning, in rank order and without a score.

    It used to answer `(score, entity_id)` pairs above a similarity threshold, and both parts were
    wrong. The score was weighed against keyword scores on a scale that says nothing about them, and
    the threshold was a number nobody had measured against an encoder: at its inherited default of
    0.75, the best true match this corpus produces scores 0.401, so the branch admitted nothing at
    any query. Rank is what the retrievers do share, so rank is what crosses the seam.
    """

    def ranked_candidates(self, query: str, limit: int) -> Sequence[SearchCandidate]: ...


def record_title(record: object) -> str | None:
    """What a reader would call this record, whatever kind it is — or `None` if it has no name.

    One owner for a fact that was spelled twice: `scoring.py` decides which field carries a kind's
    highest match weight, and `_search_hits.py` decides which field becomes the display `name`. A
    third reader asking the same question a third way is how those two come to disagree about what a
    document is called.

    `title` before `name` because a document carries both meanings under the first, and a diagram,
    entity and note carry it under the second. A connection has neither and answers `None` — which is
    correct rather than empty: it is not a thing with a title, and a caller comparing a query against
    `""` would silently match a query that is also empty.
    """
    for attribute in ("title", "name"):
        value = getattr(record, attribute, None)
        if isinstance(value, str) and value:
            return value
    return None
