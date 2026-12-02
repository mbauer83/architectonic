"""Application-layer exposure policy for the confidential assurance store.

AssuranceExposurePolicy is the single filter applied to every assurance read.
HTTP and MCP adapters call this policy and translate its typed outcomes into
their transport-specific responses. Infrastructure stores do not decide exposure.

Outcome types (sealed):
  Visible(value, scope)  — content within ceiling; caller may return it
  Locked                 — store not unlocked; HTTP 423, MCP locked envelope
  NotFound               — absent OR above-ceiling; HTTP 404, MCP not_found
  ForbiddenWrite         — write TLP exceeds ceiling; HTTP 403 (writes only)
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any, Protocol

from src.application.assurance.reader_reach import current_reach
from src.application.verification.assurance_issues import AssuranceVerificationResult
from src.domain.assurance.classification import (
    TLP_RED,
    ceiling_rank,
    content_rank,
    exceeds_ceiling,
    record_tlp,
)


def is_above_ceiling(tlp: str | None, ceiling: str | None) -> bool:
    """Return True when tlp is more sensitive than ceiling; an unrecognised level fails closed."""
    return exceeds_ceiling(tlp, ceiling)


@dataclass(frozen=True)
class PolicyScope:
    """Attached to Visible; never discloses withheld cardinality to callers."""

    #: None: the reader is cleared for nothing in the store.
    ceiling: str | None
    visibility_limited: bool  # True when ceiling < TLP:RED


@dataclass(frozen=True)
class Visible:
    """Content is within ceiling and may be returned."""

    value: Any
    scope: PolicyScope


@dataclass(frozen=True)
class Locked:
    """Store not unlocked; nothing returned."""


@dataclass(frozen=True)
class NotFound:
    """Absent OR above-ceiling — intentionally indistinguishable."""


@dataclass(frozen=True)
class ForbiddenWrite:
    """Write whose TLP exceeds ceiling (read surfaces must never emit this)."""


class AssuranceExposurePolicy:
    """Stateless per-request filter; ceiling read once at construction.

    Built in one place, `exposure_policy_of`, over the unit of work's one ceiling — the
    lowest of the deployment's, the principal's clearance and the transport's (`access.clearance`). A
    ceiling of None is a reader cleared for nothing: every record is withheld.

    Usage::

        policy = exposure_policy_of(ctx)
        if locked := policy.check_locked():
            return _423(locked)            # HTTP or MCP locked envelope
        nodes, withheld = policy.filter_nodes(store.list_nodes())
        ...
    """

    def __init__(
        self, ceiling: str | None, is_unlocked: bool, *, reads_engagement: Callable[[object], bool] | None = None,
        engagement_of: Callable[[object], str | None] | None = None, addressed: str | None = None,
    ) -> None:
        self._ceiling = ceiling
        self._unlocked = is_unlocked
        #: Whether an item recorded under an engagement is read here (7.5); None: every item is.
        self._reads_engagement = reads_engagement
        #: The engagement an item recorded under an engagement belongs to here; None: the one it records.
        self._engagement_of = engagement_of
        #: The engagement the request addressed; None for work that addressed none (the system's own).
        self._addressed = addressed

    # ── Store gate ────────────────────────────────────────────────────────────

    def check_locked(self) -> Locked | None:
        return Locked() if not self._unlocked else None

    @property
    def ceiling(self) -> str | None:
        """The most sensitive level this reader is shown; None where nothing."""
        return self._ceiling

    def admits(self, tlp: str | None) -> bool:
        """Whether content classified `tlp` may be shown to this reader; an unknown level ranks as TLP:RED."""
        return self._ceiling is not None and not exceeds_ceiling(tlp, self._ceiling)

    def scope(self) -> PolicyScope:
        limited = self._ceiling is None or ceiling_rank(self._ceiling) < content_rank(TLP_RED)
        return PolicyScope(ceiling=self._ceiling, visibility_limited=limited)

    # ── Collection filters ────────────────────────────────────────────────────

    def filter_nodes(
        self,
        nodes: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], int]:
        """Return (visible_nodes, withheld_count).

        Withheld count is safe to report (reveals no classified content).
        A node without a level ranks as TLP:RED.
        """
        visible: list[dict[str, Any]] = []
        withheld = 0
        for node in nodes:
            if self._withheld(node):
                withheld += 1
            else:
                visible.append(node)
        return visible, withheld

    def filter_edges(
        self,
        edges: list[dict[str, Any]],
        visible_node_ids: frozenset[str],
    ) -> list[dict[str, Any]]:
        """Return edges where BOTH source and target are in the visible set.

        An edge with a hidden endpoint reveals that node's existence and
        participation — both are withheld silently.
        """
        return [
            e for e in edges
            if str(e.get("source_id", "")) in visible_node_ids
            and str(e.get("target_id", "")) in visible_node_ids
            and self.reads_engagement_of(e)
        ]

    def filter_baselines(
        self,
        baselines: list[dict[str, Any]],
        visible_analysis_ids: frozenset[str],
    ) -> list[dict[str, Any]]:
        """Return the baselines sealed for an analysis in the visible set.

        A baseline carries no level or engagement of its own: it follows the analysis it was sealed
        for. One sealed for no analysis seals the whole store, and is held to the rule for a record
        that states neither — TLP:RED, and read only where an unassigned item is.
        """
        return [baseline for baseline in baselines if self._admits_baseline(baseline, visible_analysis_ids)]

    def _admits_baseline(self, baseline: Mapping[str, Any], visible_analysis_ids: frozenset[str]) -> bool:
        sealed_for = str(baseline.get("analysis_id") or "")
        return sealed_for in visible_analysis_ids if sealed_for else not self._withheld(baseline)

    def filter_security_records(
        self,
        records: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], int]:
        """Filter BOM components and vulnerabilities by TLP ceiling.

        A record without a level ranks as TLP:RED.
        """
        visible: list[dict[str, Any]] = []
        withheld = 0
        for rec in records:
            if self._withheld(rec):
                withheld += 1
            else:
                visible.append(rec)
        return visible, withheld

    def filter_analyses(
        self,
        analyses: list[dict[str, Any]],
    ) -> tuple[list[dict[str, Any]], int]:
        """Return (visible_analyses, withheld_count). An analysis without a level ranks as TLP:RED."""
        visible: list[dict[str, Any]] = []
        withheld = 0
        for analysis in analyses:
            if self._withheld(analysis):
                withheld += 1
            else:
                visible.append(analysis)
        return visible, withheld

    def filter_groups(self, groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Return the groups of an engagement the reader reads.

        A group is a folder — a name and a description — and carries no level: the analyses filed in it
        carry theirs. Its name is its engagement's, so read access to that engagement is the whole rule,
        and one that records none is read only where an unassigned item is.
        """
        return [group for group in groups if self.reads_engagement_of(group)]

    # ── Direct read ───────────────────────────────────────────────────────────

    def apply_node(self, node: dict[str, Any] | None) -> Visible | NotFound:
        """Absent and above-ceiling are intentionally indistinguishable."""
        return self._apply_record(node)

    def apply_analysis(self, analysis: dict[str, Any] | None) -> Visible | NotFound:
        """Direct analysis read: absent and above-ceiling are indistinguishable."""
        return self._apply_record(analysis)

    def _apply_record(self, record: dict[str, Any] | None) -> Visible | NotFound:
        if record is None:
            return NotFound()
        if self._withheld(record):
            return NotFound()
        return Visible(value=record, scope=self.scope())

    def _withheld(self, record: Mapping[str, Any]) -> bool:
        return not self.admits(record_tlp(record)) or not self.reads_engagement_of(record)

    def reads_engagement_of(self, record: Mapping[str, Any]) -> bool:
        """Whether the reader reads the engagement `record` was made in. A record that states none is one made
        before engagements were recorded, and is read as such (`access.clearance.AssuranceReach.reads`). A
        security component or finding states its snapshot's (`signals_schema`)."""
        if self._reads_engagement is None:
            return True
        return self._reads_engagement(record.get("engagement"))

    def engagement_of(self, record: Mapping[str, Any]) -> str | None:
        """The engagement `record` belongs to for this reader: its own, else — where it records none — the one
        engagement served, if one is (`access.clearance.AssuranceReach.engagement_of`)."""
        recorded = record.get("engagement")
        if self._engagement_of is None:
            return str(recorded) if recorded else None
        return self._engagement_of(recorded)

    def is_addressed(self, record: Mapping[str, Any]) -> bool:
        """Whether `record` is of the engagement the request addressed; work that addressed none takes any."""
        return self._addressed is None or self.engagement_of(record) == self._addressed

    # ── Aggregate redaction ───────────────────────────────────────────────────

    def redact_stats(
        self,
        visible_nodes: list[dict[str, Any]],
        all_edges: list[dict[str, Any]],
    ) -> dict[str, Any]:
        """Stats computed from visible nodes and their visible edges only."""
        visible_ids = frozenset(str(n["node_id"]) for n in visible_nodes)
        visible_edges = self.filter_edges(all_edges, visible_ids)
        by_type: dict[str, int] = {}
        for node in visible_nodes:
            t = str(node.get("node_type", ""))
            by_type[t] = by_type.get(t, 0) + 1
        return {
            "node_count": len(visible_nodes),
            "edge_count": len(visible_edges),
            "by_type": by_type,
        }

    def redact_verification(
        self,
        result: AssuranceVerificationResult,
        visible_node_ids: frozenset[str],
        *,
        known_node_ids: frozenset[str] | None = None,
    ) -> AssuranceVerificationResult:
        """Verification narrowed to what this reader may see.

        The *result* is filtered rather than its serialised form, so every number a caller then reads
        off it — the counts, and ``valid`` — is derived from the issues that survived by the one piece
        of code that already owns that derivation. Recounting beside the filter is how a response comes
        to say ``valid: false`` with no visible error, or to disclose through a count what the ceiling
        withheld from the list.

        An issue naming no node is about the store itself and stays: there is no subject to withhold.
        **An issue naming something that is not an assurance node at all is the same case**, and it was
        not treated as one: every two-way coverage finding names the *architecture element* it is about,
        which is never an assurance node id, so all 17 of them were computed, counted and then dropped
        before reaching REST or the GUI — from a reader entitled to every one.

        `known_node_ids` is what tells "not an assurance node" from "an assurance node held back", so
        withholding stays exact. Its absence keeps the old, closed behaviour: this is a confidentiality
        boundary, and a caller that cannot say which ids are assurance nodes must not thereby open it.

        Loosening it is safe on the merits. A coverage finding discloses architecture facts, which carry
        no TLP, and the *absence* of assurance content. It cannot disclose withheld content by
        inference either: the finding is computed over the whole store, so it fires only where nothing
        is bound at all — an element analysed above the ceiling produces no finding, and that silence
        says nothing.
        """
        def visible(issue: object) -> bool:
            node_id = getattr(issue, "node_id", "")
            if not node_id or node_id in visible_node_ids:
                return True
            return known_node_ids is not None and node_id not in known_node_ids

        return AssuranceVerificationResult(issues=[i for i in result.issues if visible(i)])


class ExposureSource(Protocol):
    """What the exposure policy is built from: the deployment's own ceiling and whether the store is open."""

    @property
    def max_classification(self) -> str: ...

    def is_available(self) -> bool: ...


def exposure_policy_of(source: ExposureSource) -> AssuranceExposurePolicy:
    """The exposure policy of the current unit of work — the one place it is built.

    Its ceiling is the unit of work's one ceiling (`access.clearance`): the lowest of the deployment's, the
    principal's clearance and the transport's, bound for the principal where the request was admitted.
    Every assurance read, over REST and MCP alike, is filtered by what this answers — and by the
    engagements the principal reads, which an analysis, a node and an edge each carry (7.5).
    """
    reach = current_reach(source.max_classification)
    return AssuranceExposurePolicy(
        reach.ceiling, source.is_available(), reads_engagement=reach.reads, engagement_of=reach.engagement_of,
        addressed=reach.engagement,
    )
