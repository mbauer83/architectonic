"""The shared change-routes reference (`skills/_shared/change-routes.md`) states what the product declares.

Every skill that makes or explains a change bundles a copy of this one file. The skills gate holds the tools and
arguments it names; this holds what the gate cannot read: the REST addresses of its table, the status words of its
lifecycle table, and the role and answer key it names for review.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import get_args

from src.application.access.default_policies import ENTERPRISE_MAINTAINER
from src.application.change_sets.candidate_architecture import CandidateState
from src.application.modeling.proposed_change import ProposalState
from src.domain.repository.repo_default_schemata import BASE_DOCUMENT_SCHEMAS
from src.infrastructure.rest.contracts.sync import EnterpriseSubmitResponse
from src.infrastructure.rest.route_policy import ROUTE_POLICY
from src.infrastructure.skills.catalog import SERVED_SKILLS, SHARED_DIRECTORY

REFERENCE = SERVED_SKILLS / SHARED_DIRECTORY / "change-routes.md"
TEXT = REFERENCE.read_text(encoding="utf-8")

_ROUTE = re.compile(r"`(GET|POST|PUT|PATCH|DELETE) (/api/[^`\s]+)`|`(/api/[^`\s]+)`")
_PARAMETER = re.compile(r"\{[^}]+\}")


def _shape(template: str) -> str:
    return _PARAMETER.sub("{}", template)


def _table(heading: str) -> list[list[str]]:
    section = TEXT.split(f"## {heading}", 1)[1].split("\n## ", 1)[0]
    rows = [line for line in section.splitlines() if line.startswith("|")]
    return [[cell.strip() for cell in row.strip("|").split("|")] for row in rows[2:]]


def _words(cell: str) -> set[str]:
    return set(re.findall(r"`([a-z-]+)`", cell))


def test_every_rest_address_it_names_is_served() -> None:
    served = {(row.method, _shape(row.template)) for row in ROUTE_POLICY}
    templates = {_shape(row.template) for row in ROUTE_POLICY}
    named = _ROUTE.findall(TEXT)

    assert named, "the reference names no REST address: the check reads nothing"
    for method, path, bare in named:
        if method:
            assert (method, _shape(path)) in served, f"{method} {path}"
        else:
            assert _shape(bare) in templates, bare


def test_the_lifecycle_words_are_each_kinds_own() -> None:
    from src.infrastructure.mcp.artifact_mcp.write.entity import artifact_help

    element = set(artifact_help()["conventions"]["statuses"])  # type: ignore[index]
    decision = set(BASE_DOCUMENT_SCHEMAS["adr"]["frontmatter_schema"]["properties"]["status"]["enum"])
    kinds = {
        "An element": element,
        "A decision record": decision,
        "A candidate architecture": set(get_args(CandidateState)),
        "A recorded change": set(get_args(ProposalState)),
    }
    header = [cell.strip() for cell in TEXT.split("## Lifecycle words", 1)[1].split("\n|", 2)[1].split("|")]
    rows = _table("Lifecycle words")

    assert rows
    for column, kind in enumerate(header):
        if kind in kinds:
            stated = set().union(*(_words(row[column]) for row in rows))
            assert stated, kind
            assert stated <= kinds[kind], f"{kind}: {sorted(stated - kinds[kind])}"


def test_the_review_role_and_answer_key_are_declared() -> None:
    assert f"`{ENTERPRISE_MAINTAINER}`" in TEXT
    assert "review_url" in EnterpriseSubmitResponse.model_fields and "`review_url`" in TEXT


def test_every_holder_is_a_served_skill() -> None:
    holders = {path.parent.parent.name for path in SERVED_SKILLS.glob("*/references/change-routes.md")}

    assert {"architectonic-orient", "architecture-for-implementers", "reverse-architecture"} <= holders
    assert all((SERVED_SKILLS / name / "SKILL.md").is_file() for name in holders)


def test_the_file_is_where_the_catalogue_keeps_shared_files() -> None:
    assert REFERENCE.parent == Path(SERVED_SKILLS / SHARED_DIRECTORY)
