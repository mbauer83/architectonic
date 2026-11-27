"""The assurance verification as a reader may see it, one page of findings at a time.

The verification grows with the store — 153 findings at ten times the fixture, half of the bytes
their messages, each the same sentence per rule. Both transports now answer the same page of it:

* **Exposure first.** The result is narrowed to what the reader may see before anything is counted
  or cut, so neither a count, `valid`, nor the page's total discloses a withheld finding. MCP did not
  narrow at all; it answered the whole store to any ceiling.
* **Counts describe the collection**, never the page: `valid` and the three counts are what a gate
  reads, and a page must not change them.
* **A message is stated once.** A finding names its message by key, and the page carries
  `messages`, each key's text, for the keys it uses (`response_shaping.state_once`, keyed over the
  whole collection by `text_keys`).
* **The order is total**: severity (errors first), rule, subject, message, and — for findings that
  agree on all four — their position among those twins, so a cursor neither skips nor repeats one.
"""

from __future__ import annotations

from dataclasses import dataclass

from src.application.assurance.exposure import AssuranceExposurePolicy
from src.application.assurance.fmea_architecture import ArchitectureBasis
from src.application.assurance.ports import ConfidentialAssuranceStore
from src.application.response_shaping import page_body, state_once, text_keys
from src.application.verification.assurance_issues import AssuranceIssue, AssuranceVerificationResult
from src.application.verification.assurance_verifier import verify_store
from src.domain.assurance.obligation_citation import ReferenceProvisions
from src.domain.paging import PageRequest, SortKey, page_after

_SEVERITY_RANK = {"error": "0", "warning": "1", "info": "2"}


@dataclass(frozen=True)
class _Ranked:
    issue: AssuranceIssue
    key: SortKey


def visible_verification(
    store: ConfidentialAssuranceStore,
    policy: AssuranceExposurePolicy,
    *,
    basis: ArchitectureBasis,
    provisions: ReferenceProvisions | None,
) -> AssuranceVerificationResult:
    """Every structural check over the store, narrowed to the findings this reader may see."""
    all_nodes = store.list_nodes()
    visible, _ = policy.filter_nodes(all_nodes)
    return policy.redact_verification(
        verify_store(store, basis=basis, provisions=provisions),
        frozenset(str(node["node_id"]) for node in visible),
        # Which ids are assurance nodes at all, so a finding whose subject is an *architecture*
        # element is not mistaken for one held back above the ceiling.
        known_node_ids=frozenset(str(node["node_id"]) for node in all_nodes),
    )


def _position(ranked: _Ranked) -> SortKey:
    return ranked.key


def _ranked(issues: list[AssuranceIssue]) -> list[_Ranked]:
    """The findings in their total order, twins told apart by their position among themselves."""
    twins: dict[tuple[str, ...], int] = {}
    ranked = []
    for issue in sorted(issues, key=lambda i: (_SEVERITY_RANK.get(i.severity, "9"), i.code, i.node_id, i.message)):
        identity = (_SEVERITY_RANK.get(issue.severity, "9"), issue.code, issue.node_id, issue.message)
        twins[identity] = twins.get(identity, -1) + 1
        ranked.append(_Ranked(issue, (*identity, f"{twins[identity]:06d}")))
    return ranked


def verification_page(result: AssuranceVerificationResult, page: PageRequest) -> dict[str, object]:
    """One page of `result`'s findings, the collection's verdict and counts, and the page's messages."""
    ranked = _ranked(result.issues)
    keys = text_keys((r.issue.code, r.issue.message) for r in ranked)
    cut = page_after(ranked, key=_position, limit=page.limit, cursor=page.cursor)
    messages, items = state_once(
        [
            {
                "severity": r.issue.severity, "code": r.issue.code, "message": r.issue.message,
                "node_id": r.issue.node_id, "witness": list(r.issue.witness), "subject_name": r.issue.subject_name,
            }
            for r in cut.items
        ],
        family="code", field="message", keys=keys,
    )
    return {
        "valid": result.valid,
        "error_count": len(result.errors),
        "warning_count": len(result.warnings),
        "info_count": len(result.informational),
        **page_body(cut),
        "items": items,
        "messages": messages,
    }
