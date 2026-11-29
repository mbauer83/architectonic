"""A save names every account whose writes it commits, and what was maintained for whom — never a path.
[I-20 part two]

Old behaviour: a save was authored by whoever saved, with one `Requested-by:` trailer for them. Wanda,
a writer of the space `front`, deletes her entity; a diagram of `back`, which she cannot see, drew it and
is reconciled as maintenance. Ada, an administrator, edits and saves. Her commit said only `Requested-by:
ada`: Wanda's deletion, and the change to a diagram of `back` it caused, were attributed to Ada.

Now the commit says `Changed-by:` for each of them and `Maintained-for:` for Wanda's deletion, in counts:
the diagram is in a space the readers of the log may not see, so no path and no name of it is said. A
change discarded before the save is in no commit, and the commit does not name its author.
"""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

import pytest

from src.application.access.default_policies import WRITER
from src.application.access.grants import Grant
from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.identity.roles import assign_role
from src.domain.identity.grant_scope import GrantScope
from src.domain.repository.repo_layout import ARCH_REPO, WRITE_JOURNAL
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state
from src.infrastructure.write import mutation_executor_registry, save_commit_verification
from src.infrastructure.write.authorized_mutation_executor import build_workspace_mutation_executor
from tests.support.access_fixtures import ENGAGEMENT, ServedAccounts, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.scoped_corpus import OPEN_A, SHUT_B, two_group_repository

_SPACES = {
    "front": dict.fromkeys(("entity", "connection", "diagram", "document"), frozenset({"open"})),
    "back": dict.fromkeys(("entity", "connection", "diagram", "document"), frozenset({"closed"})),
}


class _Deployment:
    def __init__(self, tmp_path: Path) -> None:
        self.root = two_group_repository(tmp_path, ENGAGEMENT)
        for command in (
            ["init", "-q", "-b", "main"], ["config", "user.email", "t@example.org"], ["config", "user.name", "T"],
            ["add", "-A"], ["commit", "-q", "-m", "Start"],
        ):
            subprocess.run(["git", *command], cwd=self.root, check=True)
        self.accounts: ServedAccounts = serving_accounts(tmp_path / "accounts", spaces=lambda: _SPACES)
        state.init_state(ArtifactRepository(shared_artifact_index(self.root), scope=UNRESTRICTED), self.root, None)
        wanda = account(self.accounts.identity, "wanda", role=None)
        assign_role(self.accounts.identity, Grant("account", wanda.id, WRITER, GrantScope(ENGAGEMENT, "front")),
                    actor="t", now=NOW)
        account(self.accounts.identity, "ada", administrator=True)
        self.wanda, self.ada = self._logged_in("wanda"), self._logged_in("ada")

    def _logged_in(self, login: str) -> Any:
        client = self.accounts.client()
        assert self.accounts.log_in(client, login).status_code == 200
        return client

    def ok(self, answer: Any) -> Any:
        assert answer.status_code in (200, 201, 204), answer.text
        return answer.json() if answer.content else None

    def create(self, client: Any, name: str, group: str) -> str:
        made = self.ok(client.post("/api/entities", headers=self.accounts.page_headers, json={
            "artifact_type": "requirement", "name": name, "group": group, "dry_run": False,
        }))
        return str(made["artifact_id"])

    def edit(self, client: Any, artifact_id: str, summary: str) -> None:
        self.ok(client.patch(f"/api/entities/{artifact_id}", headers=self.accounts.page_headers,
                             json={"summary": summary, "dry_run": False}))

    def save(self) -> str:
        saved = self.ok(self.ada.post("/api/sync/engagement/save", headers=self.accounts.page_headers,
                                      json={"message": "Save the morning's work", "push": False}))
        assert saved, "the save answered"
        return subprocess.run(["git", "log", "-1", "--format=%B"], cwd=self.root, check=True,
                              capture_output=True, text=True).stdout

    def trailer(self, message: str, key: str) -> list[str]:
        return [line.removeprefix(f"{key}: ") for line in message.splitlines() if line.startswith(f"{key}: ")]


@pytest.fixture
def deployment(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> _Deployment:
    # The corpus is made for what a reader of a space is shown, not to pass the save's verification of the
    # whole tree; that verification is held by its own tests and is not what is asked here.
    monkeypatch.setattr(save_commit_verification, "assert_repository_verifies", lambda _root: None)
    served = _Deployment(tmp_path)
    # Attributed as the backend attributes each job: by the deployment's accounts (`arch_backend`).
    monkeypatch.setattr(mutation_executor_registry, "_installed_executor", build_workspace_mutation_executor(
        mutation_executor_registry._DynamicWorkspaceSnapshots(), attribution=served.accounts.access.attribution_of,
    ))
    return served


def test_the_save_names_both_writers_and_what_was_maintained_for_whom(deployment: _Deployment) -> None:
    zeta = deployment.create(deployment.wanda, "Widget Zeta", "open")
    eta = deployment.create(deployment.ada, "Widget Eta", "closed")
    drawn = deployment.ok(deployment.ada.post("/api/diagrams", headers=deployment.accounts.page_headers, json={
        "diagram_type": "archimate-motivation", "name": "Widget view of both", "group": "closed",
        "entity_ids": [eta, zeta], "connection_ids": [], "dry_run": False,
    }))
    deployment.edit(deployment.ada, SHUT_B, "Described by Ada.")
    deployment.ok(deployment.wanda.delete(f"/api/entities/{zeta}?dry_run=false",
                                          headers=deployment.accounts.page_headers))

    message = deployment.save()

    assert deployment.trailer(message, "Requested-by") == ["ada"]
    # Wanda's entity was made and deleted before the save, so the commit holds nothing of her first write;
    # it carries her deletion by the diagram it maintained. In the order each account first wrote.
    assert deployment.trailer(message, "Changed-by") == ["ada — 3 writes", "wanda — 1 write"]
    assert deployment.trailer(message, "Maintained-for") == ["wanda (entities_delete_entity) — 1 file"]
    for hidden in ("closed", "Widget", ".puml", ".md", "projects/", "diagram-catalog", eta, Path(drawn["path"]).stem):
        assert hidden not in message, hidden
    assert not (deployment.root / ARCH_REPO / WRITE_JOURNAL).exists(), "the save consumed every record"


def test_a_change_discarded_before_the_save_is_not_named(deployment: _Deployment) -> None:
    deployment.edit(deployment.wanda, OPEN_A, "Described by Wanda.")
    subprocess.run(["git", "checkout", "--", "."], cwd=deployment.root, check=True)
    deployment.edit(deployment.ada, SHUT_B, "Described by Ada.")

    message = deployment.save()

    assert deployment.trailer(message, "Changed-by") == ["ada — 1 write"]
    assert deployment.trailer(message, "Maintained-for") == []
    assert "wanda" not in message
    assert not (deployment.root / ARCH_REPO / WRITE_JOURNAL).exists(), "the stale record went with the save"


def test_a_diagram_left_referring_to_the_deleted_entity_is_counted_and_not_named(deployment: _Deployment) -> None:
    """The other space's diagram drew nothing but her entity, so the deletion keeps it as it was, for its own
    space to deal with. The commit that carries the deletion says one was left, and not which."""
    zeta = deployment.create(deployment.wanda, "Widget Zeta", "open")
    deployment.ok(deployment.ada.post("/api/diagrams", headers=deployment.accounts.page_headers, json={
        "diagram_type": "archimate-motivation", "name": "Widget view of one", "group": "closed",
        "entity_ids": [zeta], "connection_ids": [], "dry_run": False,
    }))
    deployment.save()
    deployment.ok(deployment.wanda.delete(f"/api/entities/{zeta}?dry_run=false",
                                          headers=deployment.accounts.page_headers))

    message = deployment.save()

    assert deployment.trailer(message, "Changed-by") == ["wanda — 1 write"]
    assert deployment.trailer(message, "Maintained-for") == [
        "wanda (entities_delete_entity) — 1 diagram left referring to it",
    ]
    assert "Widget view of one" not in message and "DIA@" not in message
