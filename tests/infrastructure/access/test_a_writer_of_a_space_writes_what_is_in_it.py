"""A writer whose role is in one space writes that space's content over REST, and nothing else. [4.6, I-20]

The repository has the groups `open` and `closed`; the space `front` holds `open` and `back` holds
`closed`. Wanda writes `front`. Through the application as it is served — the decision, the write queue,
the transaction — she edits, creates and relates what is hers; a write that names or reaches `back` is
refused or does not find what it names; and the writes that are not made of judged transactions (an
icon, a repair of the engagement, a candidate, a group) are refused by the decision before they start.

After every refusal the repository is byte for byte what it was.
"""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.domain.artifact_id import connection_id, stable_conn_id, stable_id
from src.domain.identity.grant_scope import GrantScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from src.infrastructure.write.artifact_write import diagram_sync
from src.infrastructure.write.artifact_write.types import SyncDiagramToModelResult
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import (
    CROSSING,
    CROSSING_VIEW,
    OPEN_A,
    OPEN_B,
    OPEN_DOC,
    SHUT_A,
    SHUT_B,
    SHUT_DOC,
    SHUT_INSIDE,
    SHUT_VIEW,
    diagram_in,
    two_group_repository,
)

_KINDS = ("entity", "connection", "diagram", "document")
_SPACES = {
    "front": dict.fromkeys(_KINDS, frozenset({"open"})),
    "back": dict.fromkeys(_KINDS, frozenset({"closed"})),
}


@pytest.fixture
def served(tmp_path: Path) -> tuple[ServedAccounts, Path, Any]:
    root = two_group_repository(tmp_path, ENGAGEMENT)
    accounts = serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES)
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)
    wanda = account(accounts.identity, "wanda", role=None)
    assign_role(accounts.identity, Grant("account", wanda.id, WRITER, GrantScope(ENGAGEMENT, "front")), actor="t",
                now=NOW)
    browser = accounts.client()
    assert accounts.log_in(browser, "wanda").status_code == 200
    return accounts, root, browser


def _content(root: Path) -> dict[str, str]:
    return {
        str(path.relative_to(root)): hashlib.sha256(path.read_bytes()).hexdigest()
        for path in sorted(root.rglob("*")) if path.is_file() and ".arch-repo" not in path.parts
    }


_NOWHERE = "REQ@1000000299.NoSuch.widget-nowhere"
_NO_DOC = "STD@1000000298.NoSuch.widget-no-standard"
_NO_VIEW = "DIA@1000000297.NoSuch.widget-no-view"
_DEFACED = {"description": "Defaced.", "dry_run": False}
_HIDDEN_NAMES = ("Widget Gamma", "Widget Secret", "Widget Delta", "Widget view")
_NO_RELATION = stable_conn_id(connection_id(_NOWHERE, OPEN_A, "archimate-association"))


def _said(answer: Any) -> tuple[int, str]:
    """An answer's status and its error code: what a client can tell two refusals apart by."""
    is_json = answer.headers.get("content-type", "").startswith("application/json")
    detail = answer.json().get("detail") if is_json else None
    return answer.status_code, str(detail.get("code")) if isinstance(detail, dict) else ""


class TestWhatIsHers:
    def test_she_edits_an_entity_of_her_space(self, served: tuple[ServedAccounts, Path, Any]) -> None:
        accounts, root, wanda = served

        answer = wanda.patch(
            f"/api/entities/{OPEN_A}", json={"summary": "Described by Wanda.", "dry_run": False},
            headers=accounts.page_headers,
        )

        assert answer.status_code == 200, answer.text
        [stored] = list((root / "projects" / "open").rglob(f"{OPEN_A}.md"))
        assert "Described by Wanda." in stored.read_text()

    def test_she_creates_an_entity_in_her_space_and_relates_it_there(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        accounts, root, wanda = served

        made = wanda.post(
            "/api/entities", headers=accounts.page_headers,
            json={"artifact_type": "requirement", "name": "Widget Epsilon", "group": "open", "dry_run": False},
        )
        assert made.status_code == 201, made.text
        related = wanda.post(
            "/api/connections", headers=accounts.page_headers,
            json={"source_entity": made.json()["artifact_id"], "connection_type": "archimate-association",
                  "target_entity": OPEN_B, "dry_run": False},
        )

        assert related.status_code == 201, related.text
        assert list((root / "projects" / "open").rglob("*widget-epsilon.outgoing.md"))

    def test_an_edit_of_her_document_is_answered_about_her_file_and_not_a_staging_copy(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """The corpus's document type declares no schema, so the edit is refused by verification — an
        answer about her own document, which may say everything about it and must name it where it is."""
        accounts, root, wanda = served

        answer = wanda.patch(
            f"/api/documents/{OPEN_DOC}", json={"title": "Widget Standard, revised", "dry_run": False},
            headers=accounts.page_headers,
        )

        assert answer.status_code == 200 and answer.json()["wrote"] is False, answer.text
        assert answer.json()["path"] == str(root / "docs" / "standard" / "open" / f"{OPEN_DOC}.md")
        assert "transactions" not in answer.text and "staged" not in answer.text


class TestWhatIsNotHers:
    @pytest.mark.parametrize(
        ("method", "address", "body", "hidden", "unknown"),
        [
            ("patch", "/api/entities/{id}", {"summary": "Defaced.", "dry_run": False}, SHUT_A, _NOWHERE),
            ("patch", "/api/entities/{id}", {"summary": "Defaced.", "dry_run": True}, SHUT_A, _NOWHERE),
            ("delete", "/api/entities/{id}?dry_run=false", None, SHUT_A, _NOWHERE),
            ("delete", "/api/entities/{id}?dry_run=true", None, SHUT_A, _NOWHERE),
            ("patch", "/api/documents/{id}", {"title": "Defaced", "dry_run": False}, SHUT_DOC, _NO_DOC),
            ("delete", "/api/documents/{id}?dry_run=false", None, SHUT_DOC, _NO_DOC),
            ("delete", "/api/diagrams/{id}?dry_run=false", None, SHUT_VIEW, _NO_VIEW),
            ("delete", "/api/diagrams/{id}?dry_run=true", None, SHUT_VIEW, _NO_VIEW),
            ("delete", "/api/diagrams/{id}?dry_run=false", None, CROSSING_VIEW, _NO_VIEW),
            ("patch", "/api/connections/{id}", _DEFACED, SHUT_INSIDE, _NO_RELATION),
            ("patch", "/api/connections/{id}", _DEFACED, CROSSING, _NO_RELATION),
            ("delete", "/api/connections/{id}?dry_run=false", None, SHUT_INSIDE, _NO_RELATION),
            ("delete", "/api/connections/{id}?dry_run=false", None, CROSSING, _NO_RELATION),
        ],
    )
    def test_what_she_cannot_read_is_answered_as_what_does_not_exist(
        self, served: tuple[ServedAccounts, Path, Any], method: str, address: str, body: dict[str, Any] | None,
        hidden: str, unknown: str,
    ) -> None:
        accounts, root, wanda = served
        before = _content(root)

        def asked(artifact_id: str) -> Any:
            send = getattr(wanda, method)
            where = address.format(id=artifact_id)
            return send(where, headers=accounts.page_headers) if body is None else send(
                where, json=body, headers=accounts.page_headers,
            )

        of_the_hidden, of_nothing = asked(hidden), asked(unknown)

        assert _said(of_the_hidden) == _said(of_nothing), (of_the_hidden.text[:300], of_nothing.text[:300])
        assert of_the_hidden.status_code >= 400
        said = of_the_hidden.text.replace(hidden, "")  # the id is the caller's own; it may be said back
        for word in (*_HIDDEN_NAMES, "closed", "staged", "transactions"):
            assert word not in said, word
        assert _content(root) == before

    @pytest.mark.parametrize(
        ("address", "body"),
        [
            ("/api/entities", {"artifact_type": "requirement", "name": "Planted", "group": "closed", "dry_run": False}),
            ("/api/connections", {"source_entity": SHUT_A, "connection_type": "archimate-influence",
                                  "target_entity": OPEN_A, "dry_run": False}),
            ("/api/connections", {"source_entity": OPEN_A, "connection_type": "archimate-influence",
                                  "target_entity": SHUT_A, "dry_run": False}),
        ],
    )
    def test_a_write_into_or_towards_the_other_space_changes_nothing(
        self, served: tuple[ServedAccounts, Path, Any], address: str, body: dict[str, Any],
    ) -> None:
        accounts, root, wanda = served
        before = _content(root)

        answer = wanda.post(address, json=body, headers=accounts.page_headers)

        assert 400 <= answer.status_code < 500, (answer.status_code, answer.text[:300])
        for word in ("Widget Gamma", "staged", "transactions"):
            assert word not in answer.text, word
        assert _content(root) == before

    def test_moving_her_entity_into_the_other_space_is_refused_as_a_decision(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        accounts, root, wanda = served
        before = _content(root)

        answer = wanda.patch(
            f"/api/entities/{OPEN_A}", json={"group": "closed", "dry_run": False}, headers=accounts.page_headers,
        )

        assert answer.status_code == 403, answer.text[:300]
        assert answer.json()["detail"]["details"]["reason_code"] == "outside_your_scope"
        assert _content(root) == before

    def test_renaming_her_entity_does_not_count_what_followed_in_the_other_space(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """A relation in the other space names her entity and follows the rename. That it did, and how
        many files did, is not hers to be told: the answer counts what she can read."""
        accounts, root, wanda = served

        def renamed(name: str, new_name: str, *, named_from_the_other_space: bool) -> str:
            made = wanda.post(
                "/api/entities", headers=accounts.page_headers,
                json={"artifact_type": "requirement", "name": name, "group": "open", "dry_run": False},
            )
            entity = made.json()["artifact_id"]
            if named_from_the_other_space:
                folder = root / "projects" / "closed" / "model" / "motivation" / "requirement"
                outgoing = folder / f"{SHUT_A}.outgoing.md"
                outgoing.write_text(outgoing.read_text() + f"### archimate-association → {entity}\n\n")
                shared_artifact_index(root).refresh()
            answer = wanda.patch(
                f"/api/entities/{entity}", json={"name": new_name, "dry_run": False}, headers=accounts.page_headers,
            )
            assert answer.status_code == 200 and answer.json()["wrote"], answer.text
            return " ".join(answer.json()["warnings"]).replace(answer.json()["artifact_id"], "ID")

        alone = renamed("Widget Eta", "Widget Eta Two", named_from_the_other_space=False)
        followed = renamed("Widget Theta", "Widget Theta Two", named_from_the_other_space=True)

        assert followed.replace("theta", "eta") == alone, (alone, followed)
        closed = (root / "projects" / "closed" / "model" / "motivation" / "requirement" / f"{SHUT_A}.outgoing.md")
        assert "widget-theta-two" in closed.read_text(), "and the relation did follow"

    def _hers(self, accounts: ServedAccounts, wanda: Any, name: str, *, group: str = "open") -> str:
        made = wanda.post(
            "/api/entities", headers=accounts.page_headers,
            json={"artifact_type": "requirement", "name": name, "group": group, "dry_run": False},
        )
        assert made.status_code == 201, made.text
        return str(made.json()["artifact_id"])

    def test_she_deletes_her_entity_though_a_relation_she_cannot_see_names_it(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """A relation from the other space names her entity. She cannot see it and cannot remove it; it
        must not pin her entity in place, and must not be left pointing at nothing. It goes with the
        entity, and she is told of neither."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        outgoing = root / "projects" / "closed" / "model" / "motivation" / "requirement" / f"{SHUT_A}.outgoing.md"
        untouched = outgoing.read_text()
        outgoing.write_text(untouched + f"### archimate-association → {zeta}\n\n")
        shared_artifact_index(root).refresh()

        previewed = wanda.delete(f"/api/entities/{zeta}?dry_run=true", headers=accounts.page_headers)
        deleted = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert previewed.status_code == 200 and deleted.status_code in (200, 204), (previewed.text, deleted.text)
        for answer in (previewed, deleted):
            said = answer.text.replace(zeta, "")
            for word in (*_HIDDEN_NAMES, "closed", SHUT_A, "transactions"):
                assert word not in said, word
        assert not list((root / "projects" / "open").rglob("*widget-zeta*"))
        assert zeta not in outgoing.read_text(), "the relation went with the entity"
        assert f"→ {SHUT_B}" in outgoing.read_text(), "and nothing else in that file did"

    def test_a_relation_she_can_see_still_stops_her_and_is_named(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        accounts, root, wanda = served
        before = _content(root)

        answer = wanda.delete(f"/api/entities/{OPEN_B}?dry_run=false", headers=accounts.page_headers)

        assert answer.status_code == 400 and OPEN_A in answer.text, answer.text[:400]
        assert SHUT_A not in answer.text.replace(OPEN_B, ""), "what she cannot see is not listed beside it"
        assert _content(root) == before

    def test_she_deletes_her_entity_though_a_diagram_she_cannot_see_draws_it(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """A diagram of the other space, drawn from the model, shows her entity beside one of its own. Her
        deletion is not stopped by it and says nothing of it; the diagram is reconciled, so her entity
        leaves the picture and the rest of the picture stays."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        account(accounts.identity, "ada", administrator=True)
        ada = accounts.client()
        assert accounts.log_in(ada, "ada").status_code == 200
        eta = self._hers(accounts, ada, "Widget Eta", group="closed")
        drawn = ada.post("/api/diagrams", headers=accounts.page_headers, json={
            "diagram_type": "archimate-motivation", "name": "Widget view of both", "group": "closed",
            "entity_ids": [eta, zeta], "connection_ids": [], "dry_run": False,
        })
        assert drawn.status_code == 201 and drawn.json()["wrote"], drawn.text
        picture = Path(drawn.json()["path"])
        assert "Widget Zeta" in picture.read_text() and "Widget Eta" in picture.read_text()

        deleted = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert deleted.status_code in (200, 204), deleted.text
        said = deleted.text.replace(zeta, "")
        for word in (*_HIDDEN_NAMES, "closed", "Widget Eta", "Widget view of both", picture.name, "transactions"):
            assert word not in said, word
        assert not list((root / "projects" / "open").rglob("*widget-zeta*"))
        kept = picture.read_text()
        assert stable_id(zeta) not in kept and "Widget Zeta" not in kept, "her entity left the picture"
        assert eta in kept and "Widget Eta" in kept, "and what else it drew stayed"

    def test_a_diagram_she_cannot_see_that_drew_nothing_else_is_kept_as_it_was(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """Her entity is all the other space's diagram draws. Reconciling it would leave nothing, and a
        diagram is its own space's to remove: it is kept, byte for byte, for its readers to deal with —
        and her deletion goes through without a word of it."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        account(accounts.identity, "ada", administrator=True)
        ada = accounts.client()
        assert accounts.log_in(ada, "ada").status_code == 200
        drawn = ada.post("/api/diagrams", headers=accounts.page_headers, json={
            "diagram_type": "archimate-motivation", "name": "Widget view of one", "group": "closed",
            "entity_ids": [zeta], "connection_ids": [], "dry_run": False,
        })
        assert drawn.status_code == 201 and drawn.json()["wrote"], drawn.text
        picture = Path(drawn.json()["path"])
        as_drawn = picture.read_bytes()

        deleted = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert deleted.status_code in (200, 204), deleted.text
        assert "Widget view of one" not in deleted.text and picture.name not in deleted.text
        assert not list((root / "projects" / "open").rglob("*widget-zeta*"))
        assert picture.read_bytes() == as_drawn

    def test_a_diagram_she_cannot_see_that_cannot_be_reconciled_refuses_in_one_fixed_sentence(
        self, served: tuple[ServedAccounts, Path, Any], monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """A diagram of the other space lists her entity, and reconciling it fails — here because the
        reconcile is made to, in words that name the diagram, as an operation's own refusal does. Her
        deletion is refused in the one sentence that says nothing of what is there, and nothing of the
        deletion is published."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        diagram_in(root, "closed", "DIA@1000000296.ShutZeta.widget-zeta-view", [SHUT_A, zeta], [])

        def refuses(**asked: Any) -> Any:
            raise ValueError(f"Diagram '{asked['artifact_id']}' cannot be written")

        monkeypatch.setattr(diagram_sync, "refresh_diagram", refuses)
        shared_artifact_index(root).refresh()
        before = _content(root)

        answer = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert answer.status_code == 403, answer.text[:400]
        assert answer.json()["detail"]["message"] == (
            "This change would leave content you can't see inconsistent. Ask an administrator of the engagement."
        )
        assert "ShutZeta" not in answer.text and "widget-zeta-view" not in answer.text
        assert _content(root) == before

    def test_a_diagram_she_cannot_see_that_the_reconcile_cannot_write_refuses_her_deletion(
        self, served: tuple[ServedAccounts, Path, Any],
    ) -> None:
        """The other space's diagram lists her entity beside one of its own that it cannot draw. Without
        hers the picture has no element, which the product does not write; the diagram would go on
        naming an entity that is gone, so her deletion is refused and nothing is changed."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        account(accounts.identity, "ada", administrator=True)
        ada = accounts.client()
        assert accounts.log_in(ada, "ada").status_code == 200
        drawn = ada.post("/api/diagrams", headers=accounts.page_headers, json={
            "diagram_type": "archimate-motivation", "name": "Widget view of both", "group": "closed",
            "entity_ids": [SHUT_A, zeta], "connection_ids": [], "dry_run": False,
        })
        assert drawn.status_code == 201 and drawn.json()["wrote"], drawn.text
        before = _content(root)

        answer = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert answer.status_code == 403, answer.text[:400]
        assert "Widget view of both" not in answer.text and SHUT_A not in answer.text
        assert _content(root) == before

    def test_a_reconcile_that_leaves_her_entity_named_refuses_her_deletion(
        self, served: tuple[ServedAccounts, Path, Any], monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Whether a diagram was made consistent is asked of the repository afterwards, not taken from
        what the reconcile says of itself: one that reports a write and leaves the reference refuses."""
        accounts, root, wanda = served
        zeta = self._hers(accounts, wanda, "Widget Zeta")
        diagram_in(root, "closed", "DIA@1000000296.ShutZeta.widget-zeta-view", [SHUT_A, zeta], [])
        shared_artifact_index(root).refresh()
        before = _content(root)

        def writes_nothing(**asked: Any) -> Any:
            return SyncDiagramToModelResult(
                wrote=True, path=asked["repo_root"], artifact_id=asked["artifact_id"], content=None, warnings=[],
                verification={"valid": True}, removed_entity_ids=[], removed_connection_ids=[], deleted_diagram=False,
            )

        monkeypatch.setattr(diagram_sync, "refresh_diagram", writes_nothing)

        answer = wanda.delete(f"/api/entities/{zeta}?dry_run=false", headers=accounts.page_headers)

        assert answer.status_code == 403, answer.text[:400]
        assert _content(root) == before

    @pytest.mark.parametrize(
        ("address", "body"),
        [
            ("/api/connections/cleanup-broken-refs", {"dry_run": False}),
            ("/api/candidates", {"record": {"name": "Rework", "rationale": "Too large."}}),
            ("/api/groups/model-project", {"slug": "mine", "name": "Mine"}),
        ],
    )
    def test_a_write_not_made_of_judged_transactions_is_refused_before_it_starts(
        self, served: tuple[ServedAccounts, Path, Any], address: str, body: dict[str, Any],
    ) -> None:
        accounts, root, wanda = served
        before = _content(root)

        answer = wanda.post(address, json=body, headers=accounts.page_headers)

        assert answer.status_code in (403, 404, 405), (answer.status_code, answer.text[:300])
        assert _content(root) == before
