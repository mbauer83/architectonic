"""Which elements cite a path: REST's entity listing and MCP's artifact listing give one answer.

Both narrow their listing to `citing_artifact_ids`, so they agree by construction; this holds that over
HTTP and through the tool, with a cited directory, a cited range, two repositories and a relation.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.mcp import mcp_artifact_server
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app

_REVISION = "0123456789abcdef0123456789abcdef01234567"
_SHOP = "https://github.com/acme/shop.git"
_BILLING = "git@github.com:acme/billing.git"
_CART = "APP@1700000001.CartAA.cart"
_CHECKOUT = "APP@1700000002.ChckAA.checkout"
_INVOICE = "APP@1700000003.InvcAA.invoice"
_UNCITED = "APP@1700000004.NoneAA.uncited"


def _component(artifact_id: str, properties: dict[str, str]) -> str:
    rows = "".join(f"| {name} | {value} |\n" for name, value in properties.items()) or "| (none) | (none) |\n"
    name = artifact_id.rsplit(".", 1)[-1]
    return (
        f"---\nartifact-id: {artifact_id}\nartifact-type: application-component\nname: {name}\n"
        f"version: 0.1.0\nstatus: active\n---\n\n<!-- §content -->\n\n## {name}\n\nA component.\n\n"
        f"## Properties\n\n| Attribute | Value |\n|---|---|\n{rows}\n<!-- §display -->\n"
    )


def _cited(repository: str, *paths: str, revision: str | None = None) -> dict[str, str]:
    block = {"Source Repository": repository, "Source Paths": json.dumps(list(paths))}
    return {**block, "Source Revision": revision} if revision else block


@pytest.fixture()
def repo_root(tmp_path: Path) -> Path:
    root = tmp_path / "engagements" / "ENG-CITE" / "architecture-repository"
    folder = root / "model" / "application" / "application-component"
    folder.mkdir(parents=True)
    # The shipped schema, as any repository holds it: `Source Paths` is read as a list because it is declared one.
    schemata = root / ".arch-repo" / "schemata"
    schemata.mkdir(parents=True)
    for name in ("attributes.application-component.schema.json", "connection-metadata.archimate-serving.schema.json"):
        (schemata / name).write_text(json.dumps(DEFAULT_SCHEMATA[name]), encoding="utf-8")
    components = {
        _CART: _cited(_SHOP, "src/shop/"),
        _CHECKOUT: _cited(_SHOP, "src/shop/checkout.py#L10-L42", revision=_REVISION),
        _INVOICE: _cited(_BILLING, "src/shop/invoice.py"),
        _UNCITED: {},
    }
    for artifact_id, properties in components.items():
        (folder / f"{artifact_id}.md").write_text(_component(artifact_id, properties), encoding="utf-8")
    (folder / f"{_CART}.outgoing.md").write_text(
        f"---\nsource-entity: {_CART}\nversion: 0.1.0\nstatus: active\n---\n\n<!-- §connections -->\n\n"
        f"### archimate-serving → {_CHECKOUT}\n\n```yaml\nSource Repository: {_SHOP}\n"
        "Source Paths:\n- src/shop/api.py\n```\n\nServes checkout.\n",
        encoding="utf-8",
    )
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    return root


@pytest.fixture()
def client(repo_root: Path):
    from starlette.testclient import TestClient

    from src.infrastructure.app_bootstrap import install_module_registry
    from src.infrastructure.rest.routers.entities.router import router as entities_router

    app = build_api_app(entities_router)
    install_module_registry(app)
    return TestClient(app)


def _over_rest(client, **params: str) -> set[str]:
    response = client.get("/api/entities", params=params)
    assert response.status_code == 200, response.text
    return {row["artifact_id"] for row in response.json()["items"]}


def _through_mcp(repo_root: Path, *, record_types: list[str] | None = None, **params: str) -> set[str]:
    tool = mcp_artifact_server.mcp_read._tool_manager._tools["artifact_query_list_artifacts"]
    listed = tool.fn(
        repo_root=str(repo_root), repo_scope="engagement", include_record_types=record_types or ["entities"],
        limit=200, **params,
    )
    return {row["artifact_id"] for row in listed["items"]}


@pytest.mark.parametrize(
    ("params", "expected"),
    [
        ({"source_path": "src/shop/cart.py"}, {_CART}),
        ({"source_path": "src/shop/checkout.py"}, {_CART, _CHECKOUT}),
        ({"source_path": "src/shop/invoice.py"}, {_CART, _INVOICE}),
        (
            {"source_path": "src/shop/invoice.py", "source_repository": "https://github.com/acme/billing"},
            {_INVOICE},
        ),
        ({"source_path": "src/shop/"}, {_CART, _CHECKOUT, _INVOICE}),
        ({"source_path": "docs/readme.md"}, set()),
    ],
)
def test_both_surfaces_name_the_same_elements(client, repo_root: Path, params: dict, expected: set) -> None:
    assert _over_rest(client, **params) == expected
    assert _through_mcp(repo_root, **params) == expected


def test_without_a_path_nothing_is_narrowed(client, repo_root: Path) -> None:
    everything = {_CART, _CHECKOUT, _INVOICE, _UNCITED}

    assert _over_rest(client) == everything
    assert _through_mcp(repo_root) == everything


def test_a_relation_citing_the_path_is_listed_through_mcp(repo_root: Path) -> None:
    connections = _through_mcp(repo_root, record_types=["connections"], source_path="src/shop/api.py")

    assert len(connections) == 1
    assert next(iter(connections)).startswith(_CART.rsplit(".", 1)[0])


@pytest.mark.parametrize("params", [{"source_path": "src/*.py"}, {"source_repository": _SHOP}])
def test_both_surfaces_refuse_what_names_no_query(client, repo_root: Path, params: dict) -> None:
    assert client.get("/api/entities", params=params).status_code == 422
    with pytest.raises(ValueError):
        _through_mcp(repo_root, **params)
