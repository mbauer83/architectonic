"""An entity read says where each address its attributes hold leads, by the element's own schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.application.artifacts.query import ArtifactRepository
from src.application.artifacts.visibility import UNRESTRICTED
from src.domain.repository.repo_default_schemata import DEFAULT_SCHEMATA
from src.infrastructure.artifact_index import shared_artifact_index
from src.infrastructure.rest.routers import state as gui_state
from tests.support.api_app import build_api_app

_REVISION = "0123456789abcdef0123456789abcdef01234567"
_SHOP = "APP@1700000001.ShopAA.shop"
_SCHEMA = "attributes.application-component.schema.json"


@pytest.fixture()
def client(tmp_path: Path):
    from starlette.testclient import TestClient

    from src.infrastructure.app_bootstrap import install_module_registry
    from src.infrastructure.rest.routers.entities.router import router as entities_router

    root = tmp_path / "engagements" / "ENG-LINK" / "architecture-repository"
    schemata = root / ".arch-repo" / "schemata"
    schemata.mkdir(parents=True)
    (schemata / _SCHEMA).write_text(json.dumps(DEFAULT_SCHEMATA[_SCHEMA]), encoding="utf-8")
    folder = root / "model" / "application" / "application-component"
    folder.mkdir(parents=True)
    rows = (
        "| Source Repository | git@github.com:acme/shop.git |\n"
        f"| Source Revision | {_REVISION} |\n"
        '| Source Paths | ["src/shop/", "src/shop/cart.py#L10-L42"] |\n'
    )
    (folder / f"{_SHOP}.md").write_text(
        f"---\nartifact-id: {_SHOP}\nartifact-type: application-component\nname: Shop\nversion: 0.1.0\n"
        f"status: active\n---\n\n<!-- §content -->\n\n## Shop\n\nThe shop.\n\n## Properties\n\n"
        f"| Attribute | Value |\n|---|---|\n{rows}\n<!-- §display -->\n",
        encoding="utf-8",
    )
    gui_state.init_state(ArtifactRepository(shared_artifact_index([root]), scope=UNRESTRICTED), root, None)
    app = build_api_app(entities_router)
    install_module_registry(app)
    return TestClient(app)


_EXPECTED = [
    {"attribute": "Source Repository", "text": "git@github.com:acme/shop.git", "state": "external",
     "href": "https://github.com/acme/shop"},
    {"attribute": "Source Paths", "text": "src/shop/", "state": "external",
     "href": f"https://github.com/acme/shop/tree/{_REVISION}/src/shop"},
    {"attribute": "Source Paths", "text": "src/shop/cart.py#L10-L42", "state": "external",
     "href": f"https://github.com/acme/shop/blob/{_REVISION}/src/shop/cart.py#L10-L42"},
]


@pytest.mark.parametrize("address", [f"/api/entities/{_SHOP}", f"/api/entities/{_SHOP}/context"])
def test_both_entity_reads_carry_the_links(client, address: str) -> None:
    response = client.get(address)
    assert response.status_code == 200, response.text
    body = response.json()
    entity = body.get("entity", body)

    assert entity["attribute_links"] == _EXPECTED
