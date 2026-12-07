"""The occurrence evidence of a matrix answer, stated once per (element, concern class).

What the model knows about an element depends on the element and on the failure mode's concern
class — security findings belong in a security rationale and nowhere else — and on nothing else. So
every recorded failure mode of one element with one concern class cites exactly the same facts. The
concern class is part of the key only where it changes them (`evidence_concern`): without anchored
findings a safety and a security failure mode of one element cite one text, and it is stated once.

Each cell used to carry its own copy of the drafted rationale, and the derivation ran once per cell.
The draft grows with the element's neighbourhood (every sibling sharing a provider is a line), so
the copies made a grid of fifty rows exceed the transport's event limit. Here the evidence is
derived once per key, and a cell names the key.

The key is opaque. It is composed here and looked up in the same answer's table; nothing reads it
apart, so its spelling is free to change.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass, field, replace

from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.fmea_occurrence_evidence import (
    ElementSecurityBasis,
    OccurrenceEvidence,
    drafted,
    evidence_concern,
    occurrence_evidence,
)
from src.domain.paging import PageRequest

#: The page a reader gets who asks for none: the first, at the evidence's own size.
FIRST_PAGE = PageRequest()


@dataclass(frozen=True)
class KeyedEvidence:
    """One entry of the table: whose evidence it is, and the evidence."""

    key: str
    element_id: str
    concern_class: str
    """The concern class this evidence is specific to, or "" where it holds for every one."""
    evidence: OccurrenceEvidence

    def page(self, request: PageRequest = FIRST_PAGE) -> dict[str, object]:
        """One page of the evidence: the facts it states, how many there are, and how to read on.

        A hub's evidence grows with its neighbourhood — every sibling sharing a provider is a
        common-cause line — so no answer states all of it. `next_cursor` continues it through the
        failure mode's own factor read, on whichever surface stated this page.
        """
        facts = self.evidence.page(request)
        return {
            "element_id": self.element_id,
            "concern_class": self.concern_class,
            # Facts, never a value: what the model already knows, offered to whoever is about to
            # judge. Nothing here suggests a rank.
            "fact_lines": drafted(facts.items),
            # What an author ticks: one row per kind, every row on every page. A judgement names the rows
            # it rests on, and each row's digest is what holds it to them.
            "rows": [
                {"kind": row.kind, "statement": row.statement, "count": row.count, "digest": row.digest}
                for row in self.evidence.rows
            ],
            "total": facts.total,
            "next_cursor": facts.next_cursor,
        }


def evidence_key(element_id: str, concern_class: str) -> str:
    """The table key for one element under the concern class as far as it changes the evidence."""
    return f"{element_id}|{concern_class}"


@dataclass
class EvidenceTable:
    """The evidence one answer cites, derived on first use of each key and never again.

    Mutable on purpose and short-lived: one table belongs to one request, and filling it lazily is
    what keeps an element that no recorded failure mode cites from being derived at all.
    """

    basis: ArchitectureBasis = field(default_factory=ArchitectureBasis)
    security: Mapping[str, ElementSecurityBasis] = field(default_factory=dict)
    _entries: dict[str, KeyedEvidence] = field(default_factory=dict)

    def evidence_for(self, element_id: str, concern_class: str) -> KeyedEvidence:
        """The evidence a failure mode of `concern_class` on `element_id` cites, derived at most once."""
        security = self.security.get(element_id, ElementSecurityBasis())
        concern = evidence_concern(
            concern_class,
            vulnerability_ids=security.vulnerability_ids,
            sbom_anchored=bool(security.vulnerability_ids),
        )
        key = evidence_key(element_id, concern)
        if key not in self._entries:
            self._entries[key] = KeyedEvidence(
                key=key,
                element_id=element_id,
                concern_class=concern,
                evidence=self._derive(element_id, concern, security),
            )
        return self._entries[key]

    def _derive(self, element_id: str, concern_class: str, security: ElementSecurityBasis) -> OccurrenceEvidence:
        evidence = occurrence_evidence(
            element_id,
            concern_class=concern_class,
            edges=self.basis.edges,
            connections=self.basis.connections,
            entities=self.basis.entities,
            vulnerability_ids=security.vulnerability_ids,
            sbom_anchored=bool(security.vulnerability_ids),
            security_basis_snapshot_id=security.snapshot_id,
        )
        # Where the architecture model could not be read there is nothing a judgement could be held to, so no
        # row is offered for ticking: a judgement citing one would never apply (`judgement_holds`).
        return evidence if self.basis.assembled else replace(evidence, rows=())

    def payload(self) -> dict[str, dict[str, object]]:
        """The table as a matrix page states it: key → whose evidence, and its first page of facts."""
        return {key: entry.page() for key, entry in sorted(self._entries.items())}
