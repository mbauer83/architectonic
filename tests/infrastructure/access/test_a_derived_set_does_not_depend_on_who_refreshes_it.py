"""A diagram's derived set is computed over the whole of its repository, whoever refreshes it. [B197]

What a view derivation selects is stored in the diagram and read by everyone who reads the diagram, so it
cannot be the refresher's view of the model: a refresher who could not see part of it would store less than
one who could, and the next would find it "new". So the derivation is evaluated over the whole repository,
and both of its reads narrow:

* the refresh answers its refresher only where they read everything it reaches. Otherwise it is refused,
  in words that name nothing of what is out of their sight and count none of it;
* the stored set is read through the diagram, and a diagram that records anything its reader cannot see is
  not read by them (`application.artifacts.scoped_store`). What its derivation selects is what it records,
  as what it draws is.

Before, the refresh answered every refresher the ids of what they could not read, and a diagram whose
derivation named an entity it did not draw was read with that id in it. [B199] A derivation also records
witness paths by their keys (`domain.relationships.path_key`), and a diagram whose derivation recorded a path
through a hidden relation was still read, its key naming the relation. A diff applied by hand
(`apply-diff`) wrote into a diagram the ids of entities its writer could not see.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from src.application.artifacts.repository import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.application.derivation.refresh import compute_revision
from src.application.identity.tokens import mint_token, principal_of_token
from src.domain.identity.token_scope import TokenScope
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server as mcp
from src.infrastructure.rest.routers import state
from tests.support.access_fixtures import ENGAGEMENT, out_of_the_way_of_the_limits, serving_accounts
from tests.support.identity_fixtures import NOW, account
from tests.support.tool_calls import called_as

_NO_REQUIREMENTS = '''
@id("requirements-are-read-by-nobody")
forbid(principal, action in Action::"read", resource)
when { resource is Collection && resource.type == "requirement" };
'''
_SECRET = "Widget Secret Requirement"


def _derivation(selection: dict[str, object] | None = None) -> dict[str, object]:
    return {
        "id": "scope", "strategy": "viewpoint_execution", "strategy_version": 1,
        "source_model_snapshot": {"repo_scope": "engagement"}, "parameters": {"query": {}},
        **({"selection": selection} if selection else {}),
    }


def _created(root: Path, **stated: Any) -> Any:
    result = stated.pop("make")(**stated, dry_run=False, repo_root=str(root))
    assert result["wrote"], result
    return result["artifact_id"]


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> dict[str, Any]:
    tmp_path = tmp_path_factory.mktemp("derived")
    root = tmp_path / "engagements" / ENGAGEMENT / "architecture-repository"
    (root / "model").mkdir(parents=True)
    (root / "diagram-catalog" / "diagrams").mkdir(parents=True)
    # Authored as the system: bound to nobody, the tools read and write everything.
    app = _created(root, make=mcp.artifact_create_entity, artifact_type="application-component", name="Widget App")
    secret = _created(root, make=mcp.artifact_create_entity, artifact_type="requirement", name=_SECRET)
    reaching = _created(
        root, make=mcp.artifact_create_diagram, diagram_type="archimate-application", name="Reaching view",
        entity_ids=[app], view_derivations=[_derivation()],
    )
    recording = _created(
        root, make=mcp.artifact_create_diagram, diagram_type="archimate-application", name="Recording view",
        entity_ids=[app], view_derivations=[_derivation({"excluded_entity_ids": [secret]})],
    )
    relation = mcp.artifact_add_connection(
        source_entity=app, connection_type="archimate-association", target_entity=secret, dry_run=False,
        repo_root=str(root),
    )
    assert relation["wrote"], relation
    pathing = _created(
        root, make=mcp.artifact_create_diagram, diagram_type="archimate-application", name="Pathing view",
        entity_ids=[app], view_derivations=[_derivation({"excluded_paths": [f"{relation['artifact_id']}@fwd"]})],
    )
    _serve(root)
    whole = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    accounts = out_of_the_way_of_the_limits(serving_accounts(
        tmp_path / "accounts", deployment_policies=_NO_REQUIREMENTS,
        entity_types=lambda _engagement: {record.artifact_type for record in whole.list_entities()},
    ))
    wendy = account(accounts.identity, "wendy")
    minted = mint_token(
        accounts.identity, wendy.id, name="agent", scope=TokenScope(engagements=frozenset({ENGAGEMENT}), write=True),
        now=NOW,
    )
    return {
        "accounts": accounts, "root": root, "app": app, "secret": secret, "reaching": reaching,
        "recording": recording,
        "pathing": pathing, "relation": relation["artifact_id"],
        "wendy": principal_of_token(accounts.identity, minted.text, source=None, now=NOW),
    }


def _serve(root: Path) -> None:
    state.init_state(ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED), root, None)


def _refresh(diagram: str) -> dict[str, Any]:
    return {"artifact_id": diagram, "mode": "refresh-derivation", "derivation_id": "scope", "dry_run": True}


def _told(said: str, served: dict[str, Any]) -> list[str]:
    secret = served["secret"]
    return [word for word in (_SECRET, secret, secret.split(".")[1]) if word in said]


def _signed_in(served: dict[str, Any]) -> Any:
    accounts = served["accounts"]
    _serve(served["root"])
    browser = accounts.client()
    assert accounts.log_in(browser, "wendy").status_code == 200
    return browser


def test_a_refresh_by_a_reader_of_everything_reaches_the_requirement(served: dict[str, Any]) -> None:
    diff = mcp.artifact_edit_diagram(**_refresh(served["reaching"]), repo_root=str(served["root"]))

    assert served["secret"] in json.dumps(diff), "there is something out of the restricted refresher's sight"


def test_a_refresh_reaching_beyond_its_refresher_is_refused_naming_nothing(served: dict[str, Any]) -> None:
    _serve(served["root"])
    said = called_as(
        served["accounts"], served["wendy"], mcp.mcp_write, "artifact_edit_diagram", _refresh(served["reaching"]),
        served["root"],
    )

    assert _told(said, served) == []
    assert json.loads(said)["isError"] is True, said
    assert "outside what you may read" in said


def test_a_diagram_whose_derivation_records_what_its_reader_cannot_see_is_not_read(served: dict[str, Any]) -> None:
    accounts, root = served["accounts"], served["root"]
    _serve(root)
    browser = accounts.client()
    assert accounts.log_in(browser, "wendy").status_code == 200

    read = browser.get(f"/api/diagrams/{served['recording']}")
    listed = browser.get("/api/diagrams", params={"limit": 200}).text

    assert read.status_code == 404, read.text
    assert _told(read.text + listed, served) == [] and served["recording"] not in listed
    assert served["reaching"] in listed, "a diagram that records nothing hidden is read"
    whole = ArtifactRepository(shared_artifact_index(root), scope=UNRESTRICTED)
    assert whole.get_diagram(served["recording"]) is not None, "the system reads it"


def test_a_diagram_whose_derivation_records_a_path_through_what_its_reader_cannot_see_is_not_read(
    served: dict[str, Any],
) -> None:
    browser = _signed_in(served)

    read = browser.get(f"/api/diagrams/{served['pathing']}")
    listed = browser.get("/api/diagrams", params={"limit": 200}).text

    assert read.status_code == 404, read.text
    assert served["pathing"] not in listed and served["relation"] not in read.text + listed


_ABSENT = "REQ@1000000999.NoSuch.widget-nothing"


def _applied_by_hand(served: dict[str, Any], named: str) -> str:
    root = served["root"]
    path = shared_artifact_index(root).find_file_by_id(served["reaching"])
    assert path is not None
    diff = {"derivation_id": "scope", "selection_delta": {"add_excluded_entity_ids": [named]}}
    _serve(root)
    return called_as(served["accounts"], served["wendy"], mcp.mcp_write, "artifact_edit_diagram", {
        "artifact_id": served["reaching"], "mode": "apply-diff", "diff": diff, "base_revision": compute_revision(path),
        "dry_run": False,
    }, root)


def test_a_diff_applied_by_hand_naming_what_its_writer_cannot_see_is_refused_as_one_naming_nothing_stored(
    served: dict[str, Any],
) -> None:
    naming_the_hidden = _applied_by_hand(served, served["secret"])
    naming_nothing = _applied_by_hand(served, _ABSENT)

    assert json.loads(naming_the_hidden)["isError"] is True, naming_the_hidden
    assert naming_the_hidden.replace(served["secret"], "<named>") == naming_nothing.replace(_ABSENT, "<named>")
    stored = ArtifactRepository(shared_artifact_index(served["root"]), scope=UNRESTRICTED).get_diagram(
        served["reaching"],
    )
    assert stored is not None and served["secret"] not in json.dumps(stored.extra, default=str)


def _written_whole(served: dict[str, Any], named: str) -> str:
    _serve(served["root"])
    return called_as(served["accounts"], served["wendy"], mcp.mcp_write, "artifact_edit_diagram", {
        "artifact_id": served["reaching"], "view_derivations": [_derivation({"excluded_entity_ids": [named]})],
        "dry_run": False,
    }, served["root"])


def _created_with(served: dict[str, Any], named: str) -> str:
    _serve(served["root"])
    return called_as(served["accounts"], served["wendy"], mcp.mcp_write, "artifact_create_diagram", {
        "diagram_type": "archimate-application", "name": "Naming view", "entity_ids": [served["app"]],
        "view_derivations": [_derivation({"excluded_entity_ids": [named]})], "dry_run": False,
    }, served["root"])


@pytest.mark.parametrize("written", [_written_whole, _created_with], ids=["edited-whole", "created"])
def test_a_whole_derivation_naming_what_its_writer_cannot_see_is_refused_as_one_naming_nothing_stored(
    served: dict[str, Any], written: Any,
) -> None:
    """[B203] A whole `view_derivations` value is held to what its writer reads, as a diff applied by hand is."""
    naming_the_hidden = written(served, served["secret"])
    naming_nothing = written(served, _ABSENT)

    assert json.loads(naming_the_hidden)["isError"] is True, naming_the_hidden
    assert naming_the_hidden.replace(served["secret"], "<named>") == naming_nothing.replace(_ABSENT, "<named>")
    whole = ArtifactRepository(shared_artifact_index(served["root"]), scope=UNRESTRICTED)
    assert served["secret"] not in json.dumps([one.extra for one in whole.list_diagrams()], default=str).replace(
        json.dumps(whole.get_diagram(served["recording"]).extra, default=str), "",  # type: ignore[union-attr]
    )
