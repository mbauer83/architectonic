"""The four assurance aggregate contracts, held against the functions that produce them.

Third instance of one lesson: a DTO written from a guess rather than from the producer is a closed model
that rejects every real response. `DocumentReference` made `GET /api/entities/{id}` answer 500 that way.
So stats, coverage, the risk register and verification each get their field sets compared against the
dict literals the application layer actually returns.

The comparison reads the producers' *source*. Calling them needs an unlocked SQLCipher store populated
into a particular shape, and the question here is which keys the code can emit — a property of the code,
not of a fixture.
"""

from __future__ import annotations

import ast
import pathlib

from src.application.assurance import exposure, queries
from src.application.verification import assurance_verification_page
from src.infrastructure.rest.contracts.assurance_queries import (
    AssuranceCoverageCounts,
    AssuranceCoverageGap,
    AssuranceCoverageResponse,
    AssuranceNodeRef,
    AssuranceRiskRegisterResponse,
    AssuranceRiskRow,
    AssuranceStatsResponse,
)
from src.infrastructure.rest.contracts.assurance_verification import (
    AssuranceArchitectureReferences,
    AssuranceVerificationIssue,
    AssuranceVerifyResponse,
)
from src.infrastructure.rest.contracts.paging import PageEnvelope

# Asked of the modules rather than spelled as paths — the same technique this file already uses for
# `assurance_issues` below. A path constant goes stale on a move with nothing to catch it, which is
# exactly what happened when these two modules were grouped into `application.assurance`.
_QUERIES = pathlib.Path(queries.__file__)
_EXPOSURE = pathlib.Path(exposure.__file__)
_VERIFIER = pathlib.Path(assurance_verification_page.__file__)


def _function(path: pathlib.Path, name: str) -> ast.AST:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef) and node.name == name:
            return node
    raise AssertionError(f"{name} not found in {path.name} — the producer moved or was renamed")


def _keys(node: ast.Dict) -> frozenset[str]:
    return frozenset(
        k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)
    )


def _returned_keys(path: pathlib.Path, name: str) -> frozenset[str]:
    """The keys of the dict this function returns."""
    for node in ast.walk(_function(path, name)):
        if isinstance(node, ast.Return) and isinstance(node.value, ast.Dict):
            return _keys(node.value)
    raise AssertionError(f"{name} no longer returns a dict literal")


def _dict_literals(path: pathlib.Path, name: str) -> list[frozenset[str]]:
    """Every dict literal inside this function, as its key set."""
    return [
        _keys(node) for node in ast.walk(_function(path, name)) if isinstance(node, ast.Dict)
    ]


def _fields(model: type) -> set[str]:
    return set(model.model_fields)  # type: ignore[attr-defined]


# ── stats ─────────────────────────────────────────────────────────────────────

def test_the_stats_contract_matches_what_redact_stats_returns() -> None:
    assert _returned_keys(_EXPOSURE, "redact_stats") == _fields(AssuranceStatsResponse)


# ── coverage ──────────────────────────────────────────────────────────────────

def test_the_coverage_envelope_matches_what_coverage_page_returns() -> None:
    """The page's own three fields are spread in from `page_body`, whose keys the envelope declares."""
    produced = _returned_keys(_QUERIES, "coverage_page") | set(_fields(PageEnvelope)) | {"items"}
    assert produced == _fields(AssuranceCoverageResponse)


def test_every_gap_category_the_producer_builds_is_a_declared_field() -> None:
    """Both directions, because the categories are named fields rather than an open map: a ninth
    category added to the producer would fail its own response, and a field no category fills would be
    a promise nothing keeps."""
    categories = _fields(AssuranceCoverageCounts)
    literals = _dict_literals(_QUERIES, "coverage_gaps")
    built = next((keys for keys in literals if keys & categories), frozenset())
    assert built == categories, (
        f"producer builds {sorted(built)}, contract declares {sorted(categories)}"
    )


def test_a_gap_entry_carries_exactly_the_node_reference_fields() -> None:
    """Every category's entries come from one of three comprehensions in that function, and all three
    build the same two-key shape. If one grows a key, this is what says so."""
    declared = _fields(AssuranceNodeRef)
    assert _fields(AssuranceCoverageGap) == declared | {"category"}, "a gap row is a node reference and its category"
    entry_shapes = [
        keys for keys in _dict_literals(_QUERIES, "coverage_gaps") if "node_id" in keys
    ]
    assert entry_shapes, "no node-reference literal found — the extraction stopped working"
    for shape in entry_shapes:
        assert shape == declared, f"entry emits {sorted(shape)}, contract declares {sorted(declared)}"


# ── risk register ─────────────────────────────────────────────────────────────

def test_the_register_envelope_is_a_page_of_risk_rows() -> None:
    assert _fields(AssuranceRiskRegisterResponse) == set(_fields(PageEnvelope)) | {"items"}


def test_a_risk_row_matches_the_row_the_producer_appends() -> None:
    declared = _fields(AssuranceRiskRow)
    rows = [keys for keys in _dict_literals(_QUERIES, "risk_register") if "treatment" in keys]
    assert len(rows) == 1, "expected one appended row literal in risk_register"
    assert rows[0] == declared, f"producer emits {sorted(rows[0])}, contract declares {sorted(declared)}"


# ── verification ──────────────────────────────────────────────────────────────

def test_the_verify_contract_is_the_page_plus_the_exposure_flag_and_the_references() -> None:
    """The route adds exactly two keys to the page. Anything else it added would be undocumented, and
    anything the producer emits that the DTO omits would be rejected. The page's own three fields are
    spread in from `page_body`, whose keys the envelope contract declares."""
    produced = _returned_keys(_VERIFIER, "verification_page") | set(_fields(PageEnvelope)) | {"items"}
    assert produced | {"visibility_limited", "architecture_references"} == _fields(AssuranceVerifyResponse)


def test_the_reference_report_matches_what_the_resolver_returns() -> None:
    from src.infrastructure.assurance import arch_ref_resolver

    returned = _returned_keys(pathlib.Path(arch_ref_resolver.__file__), "dangling_arch_refs")
    assert returned == _fields(AssuranceArchitectureReferences)


def test_an_issue_matches_the_issue_the_producer_serialises() -> None:
    declared = _fields(AssuranceVerificationIssue)
    issues = [keys for keys in _dict_literals(_VERIFIER, "verification_page") if "severity" in keys]
    assert len(issues) == 1, "expected one issue literal in verification_page"
    # `state_once` states the message once per page and leaves `message_key` in its place.
    emitted = frozenset("message_key" if key == "message" else key for key in issues[0])
    assert emitted == declared, (
        f"producer emits {sorted(emitted)}, contract declares {sorted(declared)}"
    )


def test_the_severity_values_the_result_partitions_on_are_the_permitted_ones() -> None:
    """`valid`, `error_count`, `warning_count` and `info_count` are each a filter on one severity
    string. A fifth severity added to the domain and not to this literal would arrive as a value no
    count includes and no client can render."""
    from src.application.verification import assurance_issues

    source = pathlib.Path(assurance_issues.__file__).read_text(encoding="utf-8")
    tree = ast.parse(source)
    partitioned = {
        node.comparators[0].value
        for node in ast.walk(tree)
        if isinstance(node, ast.Compare)
        and isinstance(node.left, ast.Attribute)
        and node.left.attr == "severity"
        and isinstance(node.comparators[0], ast.Constant)
    }
    permitted = set(AssuranceVerificationIssue.model_fields["severity"].annotation.__args__)  # type: ignore[union-attr]
    assert partitioned == permitted, (
        f"result partitions on {sorted(partitioned)}, contract permits {sorted(permitted)}"
    )
