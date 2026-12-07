"""What the two frequent skills bundle is true of the product: each file is held here or it is not shipped.

A skill is prose an agent follows literally. The skills gate holds the tool names and arguments a
skill spells; it cannot hold what a worked example claims an answer says, which names a reading
contract uses, or whether a bundled script still walks a listing. Each of those is held below
against a repository the test builds, never against the self-model, whose content moves.

* `architectonic-orient`: the reading contract in `SKILL.md`, `references/example-coverage-answer.md`
  and `scripts/walk_pages.py`;
* `architecture-for-implementers`: `references/example-context-pack.md` and
  `references/example-story-to-pack.md`.

An example is held twice over: its calls, in order and with their argument names, are the calls this
test makes, and every name its answer puts in bold is one those calls answered.
"""

from __future__ import annotations

import importlib.util
import json
import re
from pathlib import Path
from types import ModuleType
from typing import Any, get_args

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.paging import DEFAULT_LIMIT
from src.domain.repository.repo_default_schemata import BASE_DOCUMENT_SCHEMAS, DEFAULT_SCHEMATA
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.mcp.read_tool_responses import SEARCH_PAGE_SIZE
from src.infrastructure.mcp.refusal_details import ResponseTooLargeDetails
from src.infrastructure.rest.contracts.errors import ErrorCode
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app

SKILLS = Path(__file__).resolve().parents[2] / "skills"
ORIENT = SKILLS / "architectonic-orient"
IMPLEMENTERS = SKILLS / "architecture-for-implementers"

_CALL_LINE = re.compile(r"^([a-z_]+)\((.*)\)$")
_KEYWORD = re.compile(r"\b([a-z_]+)\s*=(?!=)")
_BOLD = re.compile(r"\*\*(.+?)\*\*")


def _tool(name: str) -> Any:
    return mcp.mcp_read._tool_manager._tools[name].fn  # noqa: SLF001 - the registration is the subject


def _example_calls(text: str) -> list[tuple[str, list[str]]]:
    """The calls an example's reads block shows: each tool with the argument names it passes."""
    block = text.split("```", 2)[1]
    calls = []
    for line in block.strip().splitlines():
        match = _CALL_LINE.match(line.strip())
        assert match, f"not a call: {line!r}"
        calls.append((match.group(1), _KEYWORD.findall(match.group(2))))
    return calls


def _answer_names(text: str) -> set[str]:
    quoted = " ".join(line.removeprefix(">").strip() for line in text.splitlines() if line.startswith(">"))
    return set(_BOLD.findall(quoted))


class _Repository:
    def __init__(self, tmp_path: Path) -> None:
        self.root = tmp_path / "engagements" / "ENG-SKILL" / "architecture-repository"
        (self.root / "model").mkdir(parents=True)
        (self.root / "diagram-catalog" / "diagrams").mkdir(parents=True)
        schemata = self.root / ".arch-repo" / "schemata"
        schemata.mkdir(parents=True)
        name = "attributes.application-component.schema.json"
        (schemata / name).write_text(json.dumps(DEFAULT_SCHEMATA[name]), encoding="utf-8")
        documents = self.root / ".arch-repo" / "documents"
        documents.mkdir(parents=True)
        for doc_type in ("adr", "standard"):
            (documents / f"{doc_type}.json").write_text(json.dumps(BASE_DOCUMENT_SCHEMAS[doc_type]), encoding="utf-8")

    def entity(self, artifact_type: str, name: str, properties: dict[str, object] | None = None) -> str:
        written = mcp.artifact_create_entity(
            artifact_type=artifact_type, name=name, properties=properties, dry_run=False, repo_root=str(self.root)
        )
        assert written["wrote"], written
        return str(written["artifact_id"])

    def relate(self, source: str, target: str, connection_type: str, description: str) -> None:
        written = mcp.artifact_add_connection(
            source_entity=source, target_entity=target, connection_type=connection_type,
            description=description, dry_run=False, repo_root=str(self.root),
        )
        assert written["wrote"], written

    def read(self, name: str, **arguments: object) -> Any:
        return _tool(name)(repo_root=str(self.root), **arguments)


@pytest.fixture()
def repository(tmp_path: Path) -> _Repository:
    return _Repository(tmp_path)


class TestTheReadingContract:
    """Each name and number the contract states is one the product declares."""

    contract = (
        (ORIENT / "SKILL.md").read_text(encoding="utf-8").split("## The reading contract", 1)[1].split("\n## ", 1)[0]
    )

    def test_the_page_sizes_are_the_products(self) -> None:
        assert f"{DEFAULT_LIMIT} rows a page (search: {SEARCH_PAGE_SIZE})" in self.contract

    def test_the_refusal_and_its_hint_are_declared(self) -> None:
        assert "response_too_large" in get_args(ErrorCode)
        assert "narrow_by" in ResponseTooLargeDetails.__annotations__
        assert "`response_too_large`" in self.contract and "`narrow_by`" in self.contract

    def test_a_page_answers_the_keys_the_contract_names(self, repository: _Repository) -> None:
        component = repository.entity("application-component", "Ledger")
        for name in ("Invoice", "Receipt", "Statement"):
            repository.relate(component, repository.entity("data-object", name), "archimate-access", "Writes it.")

        page = repository.read("artifact_query_find_connections_for", entity_id=component, limit=2)

        assert {"items", "next_cursor", "total", "every_row"} <= set(page)
        following = repository.read(
            "artifact_query_find_connections_for", entity_id=component, limit=2, cursor=page["next_cursor"]
        )
        assert following["next_cursor"] is None
        assert "`{items, next_cursor, total}`" in self.contract
        for key in ("next_cursor", "every_row", "cursor", "fields"):
            assert f"`{key}`" in self.contract
        assert '`detail="summary"`' in self.contract


class TestTheCoverageExample:
    text = (ORIENT / "references" / "example-coverage-answer.md").read_text(encoding="utf-8")

    def test_its_reads_answer_what_it_says(self, repository: _Repository) -> None:
        realised = [repository.entity("requirement", "Retry Failed Payments"),
                    repository.entity("requirement", "Show Payment Receipts")]
        repository.entity("requirement", "Refund Payments Within One Day")
        gateway = repository.entity("application-component", "Payment Gateway Adapter")
        for requirement in realised:
            repository.relate(gateway, requirement, "archimate-realization", "Implements it.")

        calls = [
            ("artifact_query_search_artifacts",
             {"query": "payment", "artifact_type": "requirement", "limit": 5, "fields": ["name"]}),
            ("artifact_query_viewpoint",
             {"action": "execute", "slug": "motivation-coverage",
              "parameters": {"scope": ["requirement"], "gaps_only": True}}),
        ]
        realisers = ("artifact_query_find_connections_for",
                     {"direction": "inbound", "conn_type": "archimate-realization", "fields": ["source_name"]})
        assert _example_calls(self.text) == [
            (name, list(arguments)) for name, arguments in calls
        ] + [(realisers[0], ["entity_id", *realisers[1]])]

        found = repository.read(calls[0][0], **calls[0][1])
        coverage = repository.read(calls[1][0], **calls[1][1])["trace_table"]
        gaps = {row["name"] for row in coverage["rows"]}
        covered = [row for row in found["items"] if row["name"] not in gaps]
        ids = {row["artifact_id"] for row in repository.read(
            "artifact_query_list_artifacts", artifact_type="requirement")["items"]}
        builders = {
            connection["source_name"]
            for requirement in ids
            for connection in repository.read(realisers[0], entity_id=requirement, **realisers[1])["items"]
        }

        assert gaps == {"Refund Payments Within One Day"} and coverage["filtered_rows"] == 1
        assert _answer_names(self.text) == {row["name"] for row in found["items"]} | builders
        assert {row["name"] for row in covered} == {"Retry Failed Payments", "Show Payment Receipts"}


def _payment_model(repository: _Repository, *, cited: bool) -> str:
    """The repository both implementer examples describe; the adapter cites `src/payments/` or nothing."""
    citation: dict[str, object] = {
        "Source Repository": "https://git.example.com/shop.git", "Source Paths": ["src/payments/"],
    }
    gateway = repository.entity("application-component", "Payment Gateway Adapter", citation if cited else None)
    requirement = repository.entity("requirement", "Retry Failed Payments")
    outcome = repository.entity("outcome", "Fewer Lost Sales")
    attempt = repository.entity("data-object", "Payment Attempt")
    checkout = repository.entity("application-component", "Checkout Service")
    repository.relate(gateway, requirement, "archimate-realization", "Retries a failed charge.")
    repository.relate(requirement, outcome, "archimate-realization", "Fewer abandoned carts.")
    repository.relate(gateway, attempt, "archimate-access", "Records every attempt.")
    repository.relate(gateway, checkout, "archimate-serving", "Checkout charges through it.")
    decision = mcp.artifact_create_document(
        doc_type="adr", title="Retry Payments With Backoff", status="accepted", dry_run=False,
        repo_root=str(repository.root),
        body=(
            "## Context\n\nProviders fail transiently.\n\n"
            f"## Decision\n\nThe [Payment Gateway Adapter]({gateway}) retries with backoff, at most three "
            "times.\n\n## Consequences\n\nA failure takes longer to report.\n"
        ),
    )
    assert decision["wrote"], decision
    return gateway


def _standard(repository: _Repository, title: str, scope: str, specification: str) -> str:
    written = mcp.artifact_create_document(
        doc_type="standard", title=title, status="accepted", dry_run=False, repo_root=str(repository.root),
        extra_frontmatter={"applies_to": ["code"]},
        body=(
            f"## Scope\n\n{scope}\n\n## Motivation\n\nFailures must be traceable.\n\n"
            f"## Summary\n\n{title}.\n\n## Specification\n\n{specification}\n"
        ),
    )
    assert written["wrote"], written
    return str(written["artifact_id"])


class TestTheContextPackExample:
    text = (IMPLEMENTERS / "references" / "example-context-pack.md").read_text(encoding="utf-8")

    def test_its_reads_answer_what_it_says(self, repository: _Repository) -> None:
        gateway = _payment_model(repository, cited=True)

        listing = {"source_path": "src/payments/retry.py", "include_record_types": ["entities", "connections"]}
        relations = {"fields": ["source_name", "target_name", "conn_type", "content_snippet"]}
        further = {"traversal": "derived", "max_hops": 2}
        assert _example_calls(self.text) == [
            ("artifact_query_list_artifacts", list(listing)),
            ("artifact_query_read_artifact", ["artifact_id", "detail"]),
            ("artifact_query_read_artifact", ["artifact_id", "section"]),
            ("artifact_query_find_connections_for", ["entity_id", *relations]),
            ("artifact_query_find_neighbors", ["entity_id", *further]),
        ]

        cited = repository.read("artifact_query_list_artifacts", **listing)["items"]
        assert [row["artifact_id"] for row in cited] == [gateway]
        element = repository.read("artifact_query_read_artifact", artifact_id=gateway, detail="full")
        [citing] = element["referenced_in_documents"]
        section = repository.read("artifact_query_read_artifact", artifact_id=citing["document_id"], section="Decision")
        direct = repository.read("artifact_query_find_connections_for", entity_id=gateway, **relations)["items"]
        derived = repository.read("artifact_query_find_neighbors", entity_id=gateway, **further)["neighbors"]["derived"]

        assert "at most three" in json.dumps(section)
        assert _answer_names(self.text) == {
            element["name"], citing["title"],
            *(row["target_name"] for row in direct),
            *(row["entity_name"] for row in derived),
        }


class TestTheStoryExample:
    text = (IMPLEMENTERS / "references" / "example-story-to-pack.md").read_text(encoding="utf-8")

    def test_its_reads_answer_what_it_says(self, repository: _Repository) -> None:
        gateway = _payment_model(repository, cited=False)
        retrying = next(
            row["artifact_id"] for row in repository.read("artifact_query_list_artifacts", artifact_type="requirement")
            ["items"]
        )
        diagnosable = repository.entity("requirement", "Diagnosable Failures")
        specific = _standard(
            repository, "Payment Integration Standard", f"The [Payment Gateway Adapter]({gateway}).",
            f"Every retry against the card provider sends the same idempotency key ([why]({retrying})).",
        )
        general = _standard(
            repository, "General Coding Guidelines", "All code.",
            f"Log every caught exception with the identifier of what failed ([why]({diagnosable})).",
        )

        listing = {"source_path": "src/payments/retry.py", "include_record_types": ["entities", "connections"]}
        decisions = {"query": "retry backoff", "include_record_types": ["documents"], "limit": 5}
        relations = {"fields": ["source_name", "target_name", "conn_type", "content_snippet"]}
        widening = {"action": "execute", "slug": "element-dependencies", "parameters": {"anchor": gateway},
                    "limit": 15, "fields": ["name", "type", "anchor_modeled_distance"]}
        guidelines = {"query": "coding guidelines", "include_record_types": ["documents"],
                      "artifact_type": "standard", "limit": 5}
        assert _example_calls(self.text) == [
            ("artifact_query_search_artifacts", list(decisions)),
            ("artifact_query_list_artifacts", list(listing)),
            ("artifact_query_read_artifact", ["artifact_id", "detail"]),
            ("artifact_query_read_artifact", ["artifact_id", "detail"]),
            ("artifact_query_find_connections_for", ["entity_id", *relations]),
            ("artifact_query_viewpoint", list(widening)),
            ("artifact_query_search_artifacts", list(guidelines)),
            ("artifact_query_read_artifact", ["artifact_id", "section"]),
            ("artifact_query_read_artifact", ["artifact_id", "section"]),
        ]

        assert repository.read("artifact_query_list_artifacts", **listing)["items"] == []
        found = repository.read("artifact_query_search_artifacts", **decisions)["items"][0]
        decision = repository.read("artifact_query_read_artifact", artifact_id=found["artifact_id"], detail="full")
        assert decision["title"] == "Retry Payments With Backoff", "the decision the story names ranks first"
        assert gateway in decision["content_text"]
        element = repository.read("artifact_query_read_artifact", artifact_id=gateway, detail="full")
        citing = {document["doc_type"]: document for document in element["referenced_in_documents"]}
        assert citing["adr"]["title"] == decision["title"] and citing["standard"]["document_id"] == specific
        direct = repository.read("artifact_query_find_connections_for", entity_id=gateway, **relations)["items"]
        widened = repository.read("artifact_query_viewpoint", **widening)["entities"]
        [general_hit] = repository.read("artifact_query_search_artifacts", **guidelines)["items"]
        assert general_hit["artifact_id"] == general
        sections = {
            identifier: json.dumps(repository.read(
                "artifact_query_read_artifact", artifact_id=identifier, section="Specification"))
            for identifier in (specific, general)
        }

        pack = " ".join(line.removeprefix(">").strip() for line in self.text.splitlines() if line.startswith(">"))
        for rule, section in (("sends the same idempotency key", specific),
                              ("log every caught exception with the identifier of what failed", general)):
            assert rule in sections[section].lower() and rule in pack.lower(), "the pack quotes what the guideline says"
        assert widened[0]["name"] == element["name"], "the anchor comes first, nearest first"
        assert _answer_names(self.text) == {
            element["name"], decision["title"], citing["standard"]["title"], general_hit["name"],
            *(row["target_name"] for row in direct),
            *(row["name"] for row in widened),
        }


def _walk_pages() -> ModuleType:
    spec = importlib.util.spec_from_file_location("walk_pages", ORIENT / "scripts" / "walk_pages.py")
    assert spec and spec.loader
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class TestWalkPages:
    @staticmethod
    def _over_rest(repository: _Repository, names: set[str]) -> tuple[Any, list[dict[str, str]]]:
        from starlette.testclient import TestClient

        from src.infrastructure.app_bootstrap import install_module_registry
        from src.infrastructure.rest.routers.entities.router import router as entities_router

        for name in names:
            repository.entity("requirement", name)
        gui_state.init_state(
            ArtifactRepository(shared_artifact_index([repository.root]), scope=UNRESTRICTED), repository.root, None
        )
        app = build_api_app(entities_router)
        install_module_registry(app)
        client = TestClient(app)
        pages: list[dict[str, str]] = []
        walk_pages = _walk_pages()

        def fetch(path: str, params: dict[str, str]) -> Any:
            pages.append(dict(params))
            response = client.get(path, params=params)
            if response.status_code != 200:
                raise walk_pages.refusal(response.status_code, response.content)
            return response.json()

        return (walk_pages, fetch), pages

    def test_it_walks_a_listing_of_several_pages_to_its_end(self, repository: _Repository) -> None:
        names = {f"Requirement {number}" for number in range(5)}
        (walk_pages, fetch), pages = self._over_rest(repository, names)

        rows = list(walk_pages.walk(fetch, "/api/entities", {"artifact_type": "requirement"}, limit=2))

        assert {row["name"] for row in rows} == names and len(rows) == len(names)
        assert len(pages) == 3 and "cursor" not in pages[0] and all("cursor" in page for page in pages[1:])

    def test_a_key_the_listing_does_not_declare_stops_it_with_the_keys_it_accepts(
        self, repository: _Repository
    ) -> None:
        (walk_pages, fetch), _ = self._over_rest(repository, {"Requirement"})

        with pytest.raises(walk_pages.Refused) as refused:
            list(walk_pages.walk(fetch, "/api/entities", {"colour": "red"}))

        assert str(refused.value).startswith("422 validation_error: Unknown query parameter(s): 'colour'.")
        assert "artifact_type" in str(refused.value)

    def test_it_refuses_an_answer_that_is_not_a_page(self) -> None:
        walk_pages = _walk_pages()

        with pytest.raises(walk_pages.NotAPage):
            list(walk_pages.walk(lambda path, params: {"entity": {}}, "/api/entities/x", {}))

    def test_it_stops_on_a_cursor_answered_twice(self) -> None:
        walk_pages = _walk_pages()
        looping = {"items": [{"name": "again"}], "next_cursor": "c1", "total": 1}

        with pytest.raises(walk_pages.NotAPage, match="twice"):
            list(walk_pages.walk(lambda path, params: looping, "/api/entities", {}))

    def test_the_engagement_is_part_of_the_address(self) -> None:
        address = _walk_pages().address

        assert address("https://arch.example.com/", "shop", "/api/entities") == (
            "https://arch.example.com/e/shop/api/entities"
        )
        assert address("http://localhost:8100", None, "api/search") == "http://localhost:8100/api/search"
