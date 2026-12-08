"""Plan-time reference closure: a selection that would leave a promoted document's
schema-required link or a promoted diagram's binding dangling enterprise-side is
refused BEFORE any file is written, with the missing artifact named — the failure
that previously surfaced only as a post-copy rollback with an id-less E155."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.application.artifacts.parsing import standard_alias_of
from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.verification.artifact_verifier_registry import ArtifactRegistry
from src.infrastructure.artifact_index import combined_artifact_index
from src.infrastructure.write.artifact_write.promote_execute import execute_promotion
from src.infrastructure.write.artifact_write.promote_to_enterprise import plan_promotion

_REQ = "REQ@1000000701.RfcReq.closure-requirement"
_REQ2 = "REQ@1000000702.RfcRq2.closure-second-requirement"
_PRN = "PRN@1000000703.RfcPrn.closure-principle"
_STD = "STD@1000000704.RfcStd.closure-standard"
_ARC = "ARC@1000000705.RfcArc.closure-diagram"
_APP = "APP@1000000706.RfcApp.closure-component"
_ADR = "ADR@1000000707.RfcAdr.closure-decision"


def _write(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")


def _entity_md(artifact_id: str, artifact_type: str, name: str) -> str:
    prefix, rand = artifact_id.split("@")[0], artifact_id.split(".")[1]
    return f"""\
---
artifact-id: {artifact_id}
artifact-type: {artifact_type}
name: "{name}"
version: 0.1.0
status: draft
last-updated: '2026-01-01'
---

<!-- §content -->

## {name}

<!-- §display -->

### archimate

```yaml
label: "{name}"
alias: {prefix}_{rand}
```
"""


_STANDARD_SCHEMA = """\
{
  "abbreviation": "STD",
  "name": "Standard",
  "required_sections": ["Scope", "Specification"],
  "required_entity_type_connections": ["requirement"],
  "sections": [
    {"name": "Specification", "required_entity_type_connections": ["principle"]}
  ]
}
"""


#: An ADR that must reach a standard. The `doc:` vocabulary joined `required_connections` in 0.7.0;
#: the standard schema above deliberately keeps the entity-only spelling, so both are exercised.
_ADR_SCHEMA = """\
{
  "abbreviation": "ADR",
  "name": "Architecture Decision Record",
  "required_sections": ["Decision"],
  "required_connections": ["doc:standard"]
}
"""


def _adr_md(linked_document_ids: list[str]) -> str:
    links = "\n".join(
        f"See [{did}](../../standard/closure/{did}.md)" for did in linked_document_ids
    )
    return f"""\
---
artifact-id: {_ADR}
artifact-type: document
doc-type: adr
title: Closure Decision
status: draft
version: 0.1.0
last-updated: '2026-01-01'
---

## Decision

{links}
"""


def _doc_md(links_scope: list[str], links_specification: list[str]) -> str:
    def _link_lines(ids: list[str]) -> str:
        return "\n".join(
            f"See [{aid}](../../../model/motivation/requirement/{aid}.md)"
            if aid.startswith("REQ@")
            else f"See [{aid}](../../../model/motivation/principle/{aid}.md)"
            for aid in ids
        )

    return f"""\
---
artifact-id: {_STD}
artifact-type: document
doc-type: standard
title: Closure Standard
status: draft
version: 0.1.0
last-updated: '2026-01-01'
---

## Scope

{_link_lines(links_scope)}

## Specification

{_link_lines(links_specification)}
"""


def _diagram_puml(entity_ids: list[str], connection_ids: list[str]) -> str:
    """A diagram recording *entity_ids*, whose body draws each one under its standard alias.

    The body must draw what the frontmatter records: E309 refuses a recorded entity the body does not
    declare, and the enterprise verifier runs it on the promoted copy.
    """
    entities = "\n".join(f"- {eid}" for eid in entity_ids)
    connections = "\n".join(f"- {cid}" for cid in connection_ids)
    declarations = "\n".join(f'rectangle "{eid}" as {standard_alias_of(eid)}' for eid in entity_ids)
    return f"""\
---
artifact-id: {_ARC}
artifact-type: diagram
diagram-type: architecture
name: Closure Diagram
status: draft
version: 0.1.0
last-updated: '2026-01-01'
entity-ids-used:
{entities}
connection-ids-used:
{connections}
---
@startuml
title Closure Diagram
{declarations}
@enduml
"""


@pytest.fixture()
def roots(tmp_path: Path) -> tuple[Path, Path]:
    eng = tmp_path / "engagements" / "ENG-RFC" / "architecture-repository"
    ent = tmp_path / "enterprise-repository"
    for root in (eng, ent):
        (root / "model").mkdir(parents=True, exist_ok=True)
        _write(root / ".arch-repo" / "documents" / "standard.json", _STANDARD_SCHEMA)
        _write(root / ".arch-repo" / "documents" / "adr.json", _ADR_SCHEMA)
    _write(eng / "model/motivation/requirement" / f"{_REQ}.md", _entity_md(_REQ, "requirement", "Closure Req"))
    _write(eng / "model/motivation/requirement" / f"{_REQ2}.md", _entity_md(_REQ2, "requirement", "Second Req"))
    _write(eng / "model/motivation/principle" / f"{_PRN}.md", _entity_md(_PRN, "principle", "Closure Prn"))
    _write(
        eng / "model/application/application-component" / f"{_APP}.md",
        _entity_md(_APP, "application-component", "Closure App"),
    )
    return eng, ent


def _plan(eng: Path, ent: Path, **kwargs):
    index = combined_artifact_index(eng, ent)
    registry = ArtifactRegistry(index)
    repo = ArtifactRepository(index, scope=UNRESTRICTED)
    return (
        plan_promotion(None, registry, repo, engagement_root=eng, enterprise_root=ent, **kwargs),
        registry,
    )


class TestDocumentClosure:
    def test_required_link_left_behind_blocks_and_names_the_artifact(self, roots) -> None:
        eng, ent = roots
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_PRN])

        deps = [d for d in plan.missing_dependencies if d.kind == "document_required_link"]
        assert [d.artifact_id for d in deps] == [_REQ]
        assert deps[0].required_by == _STD
        assert any(_REQ in e and _STD in e for e in plan.schema_errors)

    def test_execute_refuses_before_writing_anything(self, roots) -> None:
        eng, ent = roots
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, registry = _plan(eng, ent, document_ids=[_STD], entity_ids=[_PRN])

        result = execute_promotion(plan, eng, ent, registry)
        assert result.executed is False
        assert result.rolled_back is False
        assert result.copied_files == []
        assert not (ent / "docs").exists()
        assert result.verification_errors  # the refusal carries the plan's errors

    def test_requirement_in_the_set_satisfies_the_closure(self, roots) -> None:
        eng, ent = roots
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_REQ, _PRN])
        assert plan.missing_dependencies == []
        assert plan.schema_errors == []

    def test_enterprise_resident_requirement_satisfies_the_closure(self, roots) -> None:
        eng, ent = roots
        _write(ent / "model/motivation/requirement" / f"{_REQ}.md", _entity_md(_REQ, "requirement", "Closure Req"))
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_PRN])
        assert plan.missing_dependencies == []

    def test_any_satisfying_link_suffices(self, roots) -> None:
        eng, ent = roots
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ, _REQ2], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_REQ2, _PRN])
        assert [d for d in plan.missing_dependencies if d.kind == "document_required_link"] == []

    def test_section_level_requirement_is_checked_in_its_section(self, roots) -> None:
        eng, ent = roots
        # Principle linked in Scope only — the Specification section's requirement is unmet
        # by an engagement-only principle staying behind.
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_REQ])
        deps = [d for d in plan.missing_dependencies if d.artifact_id == _PRN]
        assert deps and deps[0].kind == "document_required_link"

    def test_absent_link_is_not_a_closure_finding(self, roots) -> None:
        eng, ent = roots
        # No requirement link at all: the engagement verifier owns that defect; closure
        # must not invent a dependency it cannot name.
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_STD], entity_ids=[_PRN])
        assert [d for d in plan.missing_dependencies if d.kind == "document_required_link"] == []


class TestRequiredDocumentClosure:
    """A required *document* reference closes exactly as a required entity does.

    The enterprise verifier raises E155 for the dangling link after the copy either way, so plan
    time is where the artifact that would fix it can still be named.
    """

    def _standard_and_adr(self, eng: Path) -> None:
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        _write(eng / "docs/adr/closure" / f"{_ADR}.md", _adr_md([_STD]))

    def test_required_document_left_behind_blocks_and_names_it(self, roots) -> None:
        eng, ent = roots
        self._standard_and_adr(eng)
        plan, _ = _plan(eng, ent, document_ids=[_ADR])

        deps = [d for d in plan.missing_dependencies if d.kind == "document_required_link"]
        assert [d.artifact_id for d in deps] == [_STD]
        assert deps[0].record_type == "document"
        assert deps[0].required_by == _ADR
        assert any(_STD in e and _ADR in e for e in plan.schema_errors)

    def test_the_required_document_in_the_set_satisfies_the_closure(self, roots) -> None:
        eng, ent = roots
        self._standard_and_adr(eng)
        plan, _ = _plan(eng, ent, document_ids=[_ADR, _STD], entity_ids=[_REQ, _PRN])
        assert [d for d in plan.missing_dependencies if d.required_by == _ADR] == []

    def test_an_enterprise_resident_document_satisfies_the_closure(self, roots) -> None:
        eng, ent = roots
        self._standard_and_adr(eng)
        _write(ent / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        plan, _ = _plan(eng, ent, document_ids=[_ADR])
        assert [d for d in plan.missing_dependencies if d.required_by == _ADR] == []

    def test_no_link_at_all_is_the_engagement_verifier_s_finding(self, roots) -> None:
        eng, ent = roots
        _write(eng / "docs/adr/closure" / f"{_ADR}.md", _adr_md([]))
        plan, _ = _plan(eng, ent, document_ids=[_ADR])
        assert [d for d in plan.missing_dependencies if d.required_by == _ADR] == []


class TestDiagramClosure:
    def test_bound_entity_left_behind_blocks_with_kind_diagram_entity(self, roots) -> None:
        eng, ent = roots
        _write(eng / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml", _diagram_puml([_APP], []))
        plan, _ = _plan(eng, ent, diagram_ids=[_ARC])
        deps = [d for d in plan.missing_dependencies if d.kind == "diagram_entity"]
        assert [d.artifact_id for d in deps] == [_APP]
        assert deps[0].required_by == _ARC

    def test_bound_entity_in_set_passes(self, roots) -> None:
        eng, ent = roots
        _write(eng / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml", _diagram_puml([_APP], []))
        plan, _ = _plan(eng, ent, diagram_ids=[_ARC], entity_ids=[_APP])
        assert plan.missing_dependencies == []

    def test_connection_endpoints_close_one_hop(self, roots) -> None:
        eng, ent = roots
        cid = f"{_APP}---{_REQ}@@archimate-realization"
        _write(eng / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml", _diagram_puml([_APP], [cid]))
        plan, _ = _plan(eng, ent, diagram_ids=[_ARC], entity_ids=[_APP])
        missing_ids = {d.artifact_id for d in plan.missing_dependencies}
        assert _REQ in missing_ids
        kinds = {d.kind for d in plan.missing_dependencies if d.artifact_id == _REQ}
        assert "diagram_connection_endpoint" in kinds

    def test_connection_with_both_endpoints_in_set_passes(self, roots) -> None:
        eng, ent = roots
        cid = f"{_APP}---{_REQ}@@archimate-realization"
        _write(eng / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml", _diagram_puml([_APP], [cid]))
        plan, _ = _plan(eng, ent, diagram_ids=[_ARC], entity_ids=[_APP, _REQ])
        assert plan.missing_dependencies == []


class TestCombinedArtifactTypesRoundTrip:
    def test_entity_document_and_diagram_promote_together(self, roots) -> None:
        """One run covering three artifact types whose closure depends on each other:
        the document requires the entity, the diagram binds it — a set containing all
        three plans clean and executes with every file landing enterprise-side."""
        eng, ent = roots
        _write(eng / "docs/standard/closure" / f"{_STD}.md", _doc_md([_REQ], [_PRN]))
        _write(eng / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml", _diagram_puml([_REQ], []))
        plan, registry = _plan(
            eng, ent, document_ids=[_STD], diagram_ids=[_ARC], entity_ids=[_REQ, _PRN]
        )
        assert plan.schema_errors == []
        assert plan.missing_dependencies == []

        result = execute_promotion(plan, eng, ent, registry)
        assert result.executed is True, result.verification_errors
        assert (ent / "model/motivation/requirement" / f"{_REQ}.md").exists()
        assert (ent / "docs/standard/closure" / f"{_STD}.md").exists()
        assert (ent / "diagram-catalog/diagrams/closure" / f"{_ARC}.puml").exists()
