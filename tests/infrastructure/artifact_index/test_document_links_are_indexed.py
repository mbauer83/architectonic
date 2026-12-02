"""Which documents link to an entity is a lookup in the index, and it answers what reading every document would.

Old behaviour: an entity read (`references_to`) and `documents_referencing_entity` both walked every document's
prose and resolved each link, per read. Alone that was ~12 ms on this project's own repository; 27 at once — as
the graph view asks — each took ~3 s, and everything served beside them waited too.

Now the index keeps, per document, the links it makes, by the file each addresses, maintained where a document is
indexed and removed. These tests hold the lookup to the scan it replaced: the scan is written here from the one
reader (`references_from`), over every document, and every entity's answer must equal it — including a link into
a section, a link to a promoted element's proxy (read as the element, one identity per element) and a link to a
file that is not there.

Every repository here is a scratch one under the test's own directory.
"""

from __future__ import annotations

import posixpath
from pathlib import Path

import pytest

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.document_links import references_from, section_at_offset
from src.application.modeling.enterprise_reference import proxied_targets
from src.application.ports import ReadableArtifactStore
from src.application.repository_confinement import repository_path
from src.domain.ontology_representation.artifact_types import EntityRecord
from src.infrastructure.artifact_index import as_elements, shared_artifact_index
from src.infrastructure.artifact_index.bootstrap import notify_paths_changed

LOCAL = "REQ@1000000701.DlxLoc.local-requirement"
OTHER = "REQ@1000000702.DlxOth.other-requirement"
LATER = "REQ@1000000703.DlxLat.later-requirement"
ELEMENT = "REQ@1000000704.DlxEle.promoted-requirement"
PROXY = "GAR@1000000705.DlxPrx.promoted-requirement"
DECISION = "ADR@1000000711.DlxAdr.a-decision"
NOTE = "ADR@1000000712.DlxNot.a-note"
CHARTER = "STD@1000000713.DlxStd.a-standard"


def _write(path: Path, content: str) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(content, encoding="utf-8")
    return path


def _entity_md(artifact_id: str, name: str, artifact_type: str = "requirement", extra: str = "") -> str:
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: {artifact_type}\nname: {name}\nversion: 0.1.0\n"
        f"status: active\nlast-updated: '2026-01-01'\n{extra}---\n\n<!-- §content -->\n\n## {name}\n"
    )


def _document_md(artifact_id: str, title: str, body: str, doc_type: str = "adr") -> str:
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: document\ndoc-type: {doc_type}\ntitle: {title}\n"
        f"status: accepted\nversion: 0.1.0\nlast-updated: '2026-01-01'\n---\n\n{body}"
    )


def _rel(target: Path, document: Path) -> str:
    return posixpath.relpath(target.as_posix(), document.parent.as_posix())


class Roots:
    def __init__(self, tmp_path: Path) -> None:
        self.engagement = tmp_path / "engagements" / "ENG-DLX" / "architecture-repository"
        self.enterprise = tmp_path / "enterprise-repository"
        requirements = self.engagement / "model" / "motivation" / "requirement"
        self.local = _write(requirements / f"{LOCAL}.md", _entity_md(LOCAL, "Local"))
        self.other = _write(requirements / f"{OTHER}.md", _entity_md(OTHER, "Other"))
        self.later = requirements / f"{LATER}.md"
        self.proxy = _write(
            self.engagement / "model" / "common" / "global-artifact-reference" / f"{PROXY}.md",
            _entity_md(PROXY, "Promoted", "global-artifact-reference", (
                f"global-artifact-id: {ELEMENT}\nglobal-artifact-type: entity\n"
                "global-artifact-entity-type: requirement\n"
            )),
        )
        self.element = _write(
            self.enterprise / "model" / "motivation" / "requirement" / f"{ELEMENT}.md", _entity_md(ELEMENT, "Promoted"),
        )
        self.decision = self.engagement / "docs" / "adr" / f"{DECISION}.md"
        _write(self.decision, _document_md(DECISION, "A decision", (
            f"## Context\n\nSee [the local one]({_rel(self.local, self.decision)}) and "
            f"[its properties]({_rel(self.local, self.decision)}#properties).\n\n"
            f"## Decision\n\nKeep [it]({_rel(self.local, self.decision)}), "
            f"drop []({_rel(self.other, self.decision)}).\n\n"
            "### Below a section\n\n"
            f"Still the decision: [promoted]({_rel(self.proxy, self.decision)}).\n\n"
            "## Consequences\n\n"
            f"A [later one]({_rel(self.later, self.decision)}), [an outside link](https://example.org/x.md), "
            "[an anchor](#context) and [nothing](../nowhere/REQ@1000000799.DlxNon.nothing.md).\n"
        )))
        self.note = self.engagement / "docs" / "adr" / "nested" / f"{NOTE}.md"
        _write(self.note, _document_md(NOTE, "A note", (
            f"Before any section: [local]({_rel(self.local, self.note)}).\n\n"
            f"## References\n\n- [The element itself]({_rel(self.element, self.note)})\n"
        )))
        self.charter = self.enterprise / "docs" / "standard" / f"{CHARTER}.md"
        _write(self.charter, _document_md(CHARTER, "A standard", (
            f"## Scope\n\nGoverns [the element]({_rel(self.element, self.charter)}).\n"
        ), doc_type="standard"))
        (self.engagement / "diagram-catalog" / "diagrams").mkdir(parents=True)

    def index(self) -> ReadableArtifactStore:
        index = shared_artifact_index([self.engagement, self.enterprise])
        index.refresh()
        return index


@pytest.fixture()
def roots(tmp_path: Path) -> Roots:
    return Roots(tmp_path)


def _scan(repo: ArtifactRepository, entity: EntityRecord) -> list[dict[str, str]]:
    """What reading every document says links to `entity` — to the element it is, and to each of its proxies."""
    proxies = proxied_targets(repo)
    element = proxies.get(entity.artifact_id, entity.artifact_id)
    identities = [element, *(proxy for proxy, target in proxies.items() if target == element)]
    files = {found.path.resolve() for identity in identities if (found := repo.get_entity(identity)) is not None}
    return [
        {
            "document_id": doc.artifact_id, "title": doc.title, "doc_type": doc.doc_type,
            "path": repository_path(doc.path, repo.repo_roots),
            "section": section_at_offset(doc.content_text, reference.start),
            "label": reference.label, "href": reference.href,
        }
        for doc in sorted(repo.list_documents(), key=lambda d: d.artifact_id)
        for reference in references_from(doc.content_text, directory=doc.path.parent)
        if reference.target in files
    ]


def _listed(repo: ArtifactRepository, artifact_id: str) -> list[dict[str, str]]:
    read = repo.read_artifact(artifact_id, mode="full")
    assert read is not None, artifact_id
    found = read["referenced_in_documents"]
    assert isinstance(found, list)
    return found


class TestTheIndexAgreesWithTheScan:
    def test_for_every_entity_in_both_tiers(self, roots: Roots) -> None:
        repo = ArtifactRepository(as_elements(roots.index()), scope=UNRESTRICTED)

        for entity in repo.list_entities():
            assert _listed(repo, entity.artifact_id) == _scan(repo, entity), entity.artifact_id

    def test_the_fixture_reaches_every_case(self, roots: Roots) -> None:
        """Guards the test above against a fixture that agrees because it finds nothing."""
        repo = ArtifactRepository(as_elements(roots.index()), scope=UNRESTRICTED)

        local = _listed(repo, LOCAL)
        assert [(row["document_id"], row["section"], row["label"]) for row in local] == [
            (DECISION, "Context", "the local one"), (DECISION, "Context", "its properties"),
            (DECISION, "Decision", "it"), (NOTE, "", "local"),
        ]
        assert local[1]["href"].endswith(f"{LOCAL}.md#properties")
        assert [(row["document_id"], row["label"]) for row in _listed(repo, OTHER)] == [(DECISION, "")]

    def test_a_link_to_the_proxy_is_a_link_to_the_element(self, roots: Roots) -> None:
        repo = ArtifactRepository(as_elements(roots.index()), scope=UNRESTRICTED)

        expected = [
            (DECISION, "Decision", "promoted"), (NOTE, "References", "The element itself"),
            (CHARTER, "Scope", "the element"),
        ]
        for asked in (ELEMENT, PROXY):
            assert [(row["document_id"], row["section"], row["label"]) for row in _listed(repo, asked)] == sorted(
                expected
            ), asked

    def test_documents_referencing_entity_reads_the_files_as_stored(self, roots: Roots) -> None:
        """The write path's question, asked of the combined view: a link to the proxy is not a link to the element,
        because a deletion of one leaves the other's file in place — but a link across the tiers is a link."""
        index = roots.index()

        assert [d.artifact_id for d in index.documents_referencing_entity(LOCAL)] == [DECISION, NOTE]
        assert [d.artifact_id for d in index.documents_referencing_entity(PROXY)] == [DECISION]
        assert [d.artifact_id for d in index.documents_referencing_entity(ELEMENT)] == [NOTE, CHARTER]
        assert [d.artifact_id for d in index.documents_referencing_entity("REQ@1000000701.DlxLoc")] == [
            DECISION, NOTE,
        ]
        assert index.documents_referencing_entity("REQ@1000000799.DlxNon.nothing") == []


class TestTheIndexFollowsTheFiles:
    def test_a_link_written_before_its_target_existed_is_found_once_it_does(self, roots: Roots) -> None:
        """The index records what a document addresses, not what was there when it was read: the target's
        arrival is the only change, and no document is re-read."""
        index = roots.index()
        repo = ArtifactRepository(as_elements(index), scope=UNRESTRICTED)
        _write(roots.later, _entity_md(LATER, "Later"))

        notify_paths_changed([roots.later])

        assert [(row["document_id"], row["section"]) for row in _listed(repo, LATER)] == [
            (DECISION, "Consequences"),
        ]
        assert [d.artifact_id for d in index.documents_referencing_entity(LATER)] == [DECISION]

    def test_re_indexing_a_document_replaces_its_links(self, roots: Roots) -> None:
        index = roots.index()
        repo = ArtifactRepository(as_elements(index), scope=UNRESTRICTED)
        _write(roots.note, _document_md(NOTE, "A note", f"## Moved\n\n[other]({_rel(roots.other, roots.note)})\n"))

        notify_paths_changed([roots.note])

        assert [row["document_id"] for row in _listed(repo, LOCAL)] == [DECISION, DECISION, DECISION]
        assert [(row["document_id"], row["section"]) for row in _listed(repo, OTHER)] == [
            (DECISION, "Decision"), (NOTE, "Moved"),
        ]
        assert [row["document_id"] for row in _listed(repo, ELEMENT)] == [DECISION, CHARTER]
        assert [d.artifact_id for d in index.documents_referencing_entity(OTHER)] == [DECISION, NOTE]

    def test_deleting_a_document_removes_its_links(self, roots: Roots) -> None:
        index = roots.index()
        repo = ArtifactRepository(as_elements(index), scope=UNRESTRICTED)
        roots.decision.unlink()

        notify_paths_changed([roots.decision])

        assert [row["document_id"] for row in _listed(repo, LOCAL)] == [NOTE]
        assert _listed(repo, OTHER) == []
        assert index.documents_referencing_entity(OTHER) == []

    def test_a_full_refresh_builds_what_the_updates_maintain(self, roots: Roots) -> None:
        """Both ways into the read model — the scan's rebuild and the store's per-file upsert and delete — end
        in the same map."""
        index = roots.index()
        _write(roots.note, _document_md(NOTE, "A note", f"## Moved\n\n[other]({_rel(roots.other, roots.note)})\n"))
        roots.decision.unlink()
        notify_paths_changed([roots.note, roots.decision])
        repo = ArtifactRepository(as_elements(index), scope=UNRESTRICTED)
        updated = {entity.artifact_id: _listed(repo, entity.artifact_id) for entity in repo.list_entities()}

        index.refresh()

        assert {entity.artifact_id: _listed(repo, entity.artifact_id) for entity in repo.list_entities()} == updated


class TestWhatAReaderMayNotSeeStaysUnseen:
    """The lookup is filtered as the scan was: a reader is shown the links of documents they are listed, to an
    entity they may read — the scan read only the documents the reader was listed."""

    @staticmethod
    def _linking(tmp_path: Path) -> Path:
        from tests.support.scoped_corpus import OPEN_A, OPEN_DOC, SHUT_A, SHUT_DOC, two_group_repository

        root = two_group_repository(tmp_path)
        requirement = Path("model") / "motivation" / "requirement"
        for group, doc_id in (("open", OPEN_DOC), ("closed", SHUT_DOC)):
            document = root / "docs" / "standard" / group / f"{doc_id}.md"
            body = "".join(
                f"[{name}](../../../projects/{held}/{requirement.as_posix()}/{entity}.md) "
                for name, held, entity in (("alpha", "open", OPEN_A), ("gamma", "closed", SHUT_A))
            )
            _write(document, _document_md(doc_id, f"Links from {group}", f"## Links\n\n{body}\n", "standard"))
        return root

    def test_a_hidden_document_and_a_hidden_entity_are_not_shown(self, tmp_path: Path) -> None:
        from src.application.artifacts.visibility import Readable, VisibilityScope
        from tests.support.scoped_corpus import OPEN_A, OPEN_DOC, SHUT_A, SHUT_DOC

        root = self._linking(tmp_path)
        everything = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
        kinds = ("entity", "connection", "diagram", "document", "scratchpad", "icon")
        reader = ArtifactRepository(
            shared_artifact_index(root),
            scope=VisibilityScope.of(Readable("engagement", kind, frozenset({"open"})) for kind in kinds),
        )
        alpha, gamma = everything.get_entity(OPEN_A), everything.get_entity(SHUT_A)
        assert alpha is not None and gamma is not None

        assert [row["document_id"] for row in _listed(everything, OPEN_A)] == [OPEN_DOC, SHUT_DOC]
        assert [row["document_id"] for row in _listed(reader, OPEN_A)] == [OPEN_DOC]
        assert reader.document_links_to_entity(gamma) == []
        assert [row.document_id for row in everything.document_links_to_entity(gamma)] == [OPEN_DOC, SHUT_DOC]
