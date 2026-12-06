"""One batch changes the model, the documents written about it and the diagrams that draw it.

`artifact_bulk_write` carried entities, connections and the creation of a document. A change that also
edits a decision record, redraws a view or removes an element took several transactions, each verified
on its own, so a repository could be left between them with a diagram drawing what was gone. These
drive the real tool on a repository the test creates, because the property is what reaches disk.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest

from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.artifact_mcp.bulk_tools import artifact_bulk_write

_ADR_SCHEMA = '{"abbreviation": "ADR", "name": "Architecture Decision Record", "required_sections": ["Context"]}'


@pytest.fixture()
def repo(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-T" / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    (root / ".arch-repo" / "documents").mkdir(parents=True)
    (root / ".arch-repo" / "documents" / "adr.json").write_text(_ADR_SCHEMA, encoding="utf-8")
    return root


def _write(repo: Path, items: list[dict[str, Any]], *, dry_run: bool = False) -> dict[str, Any]:
    return artifact_bulk_write(items=items, dry_run=dry_run, repo_root=str(repo), detail="full")


def _entity(repo: Path, name: str, artifact_type: str = "application-component") -> str:
    made = mcp.artifact_create_entity(artifact_type=artifact_type, name=name, dry_run=False, repo_root=str(repo))
    assert made["wrote"], made
    return str(made["artifact_id"])


def _body_drawing(repo: Path, *entity_ids: str) -> str:
    """The body the single tool would draw for *entity_ids*, as an author would send it."""
    drafted = mcp.artifact_create_diagram(
        name="View", diagram_type="archimate-application", entity_ids=list(entity_ids), dry_run=True,
        repo_root=str(repo),
    )
    return str(drafted["content"]).split("\n---\n", 1)[1]


def _diagram(repo: Path, *entity_ids: str) -> str:
    made = mcp.artifact_create_diagram(
        name="View", diagram_type="archimate-application", entity_ids=list(entity_ids), dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _document(repo: Path, linking_to: str | None = None) -> str:
    link = f" See [it]({linking_to})." if linking_to else ""
    made = mcp.artifact_create_document(
        doc_type="adr", title="Keep billing apart", body=f"## Context\n\nWhy.{link}\n", dry_run=False,
        repo_root=str(repo),
    )
    assert made["wrote"], made
    return str(made["artifact_id"])


def _file(repo: Path, artifact_id: str) -> Path | None:
    """The artifact's file, by the stable part of its id: a rename changes the slug."""
    stable = artifact_id.rsplit(".", 1)[0]
    found = [
        path for path in repo.rglob(f"{stable}.*")
        if path.suffix in {".md", ".puml"} and not path.name.endswith(".outgoing.md")
    ]
    return found[0] if found else None


def _committed(answer: dict[str, Any]) -> None:
    assert answer["committed"], answer
    assert all("error" not in item for item in answer["items"]), answer


class TestABatchEditsADocumentWithTheModel:
    def test_the_entity_and_the_document_change_together(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        decision = _document(repo)

        _committed(_write(repo, [
            {"op": "edit_entity", "artifact_id": billing, "name": "Invoicing"},
            {"op": "edit_document", "artifact_id": decision, "title": "Keep invoicing apart"},
        ]))

        assert "name: Invoicing" in (_file(repo, billing) or Path()).read_text(encoding="utf-8")
        assert "title: Keep invoicing apart" in (_file(repo, decision) or Path()).read_text(encoding="utf-8")

    def test_a_dry_run_writes_neither(self, repo: Path) -> None:
        decision = _document(repo)
        before = (_file(repo, decision) or Path()).read_text(encoding="utf-8")

        answer = _write(repo, [{"op": "edit_document", "artifact_id": decision, "title": "Other"}], dry_run=True)

        assert answer["batch_verification"]["valid"], answer
        assert (_file(repo, decision) or Path()).read_text(encoding="utf-8") == before


class TestABatchCarriesTheDiagramOperations:
    def test_it_creates_a_diagram_drawing_the_model(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")

        answer = _write(repo, [{
            "op": "create_diagram", "diagram_type": "archimate-application", "name": "Billing view",
            "puml": _body_drawing(repo, billing),
        }])

        _committed(answer)
        drawn = _file(repo, str(answer["items"][0]["artifact_id"]))
        assert drawn is not None and billing in drawn.read_text(encoding="utf-8")

    def test_it_renames_a_diagram_beside_an_entity_edit(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        view = _diagram(repo, billing)

        _committed(_write(repo, [
            {"op": "edit_entity", "artifact_id": billing, "summary": "Bills customers."},
            {"op": "edit_diagram", "artifact_id": view, "name": "Billing at a glance"},
        ]))

        assert "name: Billing at a glance" in (_file(repo, view) or Path()).read_text(encoding="utf-8")

    def test_a_field_the_create_does_not_take_is_refused(self, repo: Path) -> None:
        answer = _write(repo, [{
            "op": "create_diagram", "diagram_type": "archimate-application", "name": "V", "puml": "",
            "manual_layout": True,
        }])

        assert answer["committed"] is False
        assert "manual_layout" in str(answer["items"][0]["error"]), answer


class TestABatchRemovesWhatItNoLongerWants:
    def test_a_diagram_and_the_entity_it_drew_go_in_one_transaction(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        view = _diagram(repo, billing)

        # Listed entity first: the batch stages the diagram's removal before the entity's.
        _committed(_write(repo, [
            {"op": "delete_entity", "artifact_id": billing},
            {"op": "delete_diagram", "artifact_id": view},
        ]))

        assert _file(repo, billing) is None
        assert _file(repo, view) is None

    def test_an_entity_a_diagram_still_draws_is_refused_and_nothing_is_written(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        view = _diagram(repo, billing)

        answer = _write(repo, [{"op": "delete_entity", "artifact_id": billing}])

        assert answer["committed"] is False
        assert _file(repo, billing) is not None and _file(repo, view) is not None

    def test_a_document_and_a_connection_are_removed(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        rule = _entity(repo, "Bill monthly", "requirement")
        joined = mcp.artifact_add_connection(
            source_entity=billing, connection_type="archimate-realization", target_entity=rule, dry_run=False,
            repo_root=str(repo),
        )
        assert joined["wrote"], joined
        decision = _document(repo)

        _committed(_write(repo, [
            {"op": "delete_document", "artifact_id": decision},
            {"op": "delete_connection", "source_entity": billing, "connection_type": "archimate-realization",
             "target_entity": rule},
        ]))

        assert _file(repo, decision) is None
        assert "Bill monthly" not in "".join(
            path.read_text(encoding="utf-8") for path in (repo / "model").rglob("*.outgoing.md")
        )

    def test_an_entity_the_batch_created_is_named_by_its_alias(self, repo: Path) -> None:
        _committed(_write(repo, [
            {"op": "create_entity", "_ref": "new", "artifact_type": "application-component", "name": "Ledger"},
            {"op": "edit_entity", "artifact_id": "$ref:new", "summary": "Holds the books."},
        ]))

        (ledger,) = [p for p in (repo / "model").rglob("*ledger.md")]
        assert "Holds the books." in ledger.read_text(encoding="utf-8")


class TestTheStagingHoldsWhatTheBatchWrote:
    def test_a_document_the_batch_writes_is_named_when_the_entity_it_links_to_goes(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        decision = _document(repo)

        answer = _write(repo, [
            {"op": "edit_document", "artifact_id": decision,
             "body": f"## Context\n\nSee [Billing]({billing}).\n"},
            {"op": "delete_entity", "artifact_id": billing},
        ], dry_run=True)

        deletion = answer["items"][1]
        assert decision in str(deletion.get("warnings")), answer

    def test_a_document_the_batch_rewrote_without_the_link_is_not_named(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")
        decision = _document(repo, linking_to=billing)

        answer = _write(repo, [
            {"op": "edit_document", "artifact_id": decision, "body": "## Context\n\nNo link now.\n"},
            {"op": "delete_entity", "artifact_id": billing},
        ], dry_run=True)

        assert decision not in str(answer["items"][1].get("warnings")), answer


class TestADryRunShowsWhatTheBatchWouldWrite:
    def test_a_create_shows_the_file_and_an_edit_shows_the_change(self, repo: Path) -> None:
        billing = _entity(repo, "Billing")

        answer = _write(repo, [
            {"op": "create_entity", "artifact_type": "application-component", "name": "Ledger"},
            {"op": "edit_entity", "artifact_id": billing, "summary": "Bills customers."},
        ], dry_run=True)

        created, edited = answer["items"]
        assert "name: Ledger" in str(created["content"]), created
        assert "content" not in edited, edited
        added = [line for line in str(edited["diff"]).splitlines() if line.startswith("+")]
        assert any("Bills customers." in line for line in added), edited

    def test_the_compact_reply_carries_no_preview(self, repo: Path) -> None:
        answer = artifact_bulk_write(
            items=[{"op": "create_entity", "artifact_type": "application-component", "name": "Ledger",
                    "properties": {"no such property": "x"}}],
            dry_run=True, repo_root=str(repo), detail="summary",
        )

        assert all("content" not in item and "diff" not in item for item in answer["items"]), answer

    def test_a_real_write_shows_neither(self, repo: Path) -> None:
        answer = _write(repo, [{"op": "create_entity", "artifact_type": "application-component", "name": "Ledger"}])

        assert "content" not in answer["items"][0] and "diff" not in answer["items"][0], answer
