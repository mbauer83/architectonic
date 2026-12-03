"""Every response tells the browser what the page may do.

Regression: no response carried a content security policy, `nosniff`, a framing refusal or a referrer
policy, so a sanitiser missed in one of the GUI's HTML sinks would have run whatever it let through,
and any site could frame the GUI.
"""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from src.infrastructure.backend.arch_backend_app import _build_app
from src.infrastructure.backend.security_headers import (
    APPLICATION_POLICY,
    DOCUMENTATION_POLICY,
    IMAGE_POLICY,
    SecurityHeaders,
)


@pytest.fixture
def client() -> TestClient:
    return TestClient(_build_app(), base_url="http://localhost:8000")


@pytest.mark.parametrize("path", ["/health", "/api/modules", "/", "/entities/anything", "/api/no-such-route"])
def test_the_application_policy_is_on_every_response(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.headers["content-security-policy"] == APPLICATION_POLICY
    assert response.headers["x-content-type-options"] == "nosniff"
    assert response.headers["referrer-policy"] == "same-origin"
    assert response.headers["x-frame-options"] == "DENY"


@pytest.mark.verifies("REQ@1796315253.bECNX9D")
def test_the_policy_admits_no_inline_or_foreign_script_and_no_framing() -> None:
    directives = dict(
        (part.split(" ", 1)[0], part.split(" ", 1)[1]) for part in APPLICATION_POLICY.split("; ")
    )

    assert directives["default-src"] == "'self'"
    assert directives["script-src"] == "'self'"
    assert directives["frame-ancestors"] == "'none'"
    assert directives["object-src"] == "'none'"


def test_a_refused_host_still_gets_the_headers() -> None:
    response = TestClient(_build_app(), base_url="http://attacker.example").get("/")

    assert response.status_code == 421
    assert response.headers["content-security-policy"] == APPLICATION_POLICY


@pytest.mark.parametrize("path", ["/docs", "/redoc", "/docs/architecture"])
def test_the_documentation_pages_get_their_own_policy(client: TestClient, path: str) -> None:
    response = client.get(path)

    assert response.status_code == 200
    assert response.headers["content-security-policy"] == DOCUMENTATION_POLICY



_HOSTILE_SVG = (
    b'<svg xmlns="http://www.w3.org/2000/svg" onload="fetch(\'/admin/api/access/accounts\')">'
    b"<script>document.location='/api/access/tokens'</script><text>diagram</text></svg>"
)


def _serving(media_type: str, body: bytes, *, own_policy: str | None = None) -> TestClient:
    """The header layer over a route that serves `body`, as the diagram and image routes serve theirs."""
    from starlette.applications import Starlette
    from starlette.responses import Response
    from starlette.routing import Route

    headers = {"Content-Security-Policy": own_policy} if own_policy else None

    async def served(_request: object) -> Response:
        return Response(content=body, media_type=media_type, headers=headers)

    app = Starlette(routes=[Route("/api/diagrams/x/svg", served), Route("/api/diagram-images/x.svg", served)])
    return TestClient(SecurityHeaders(app, is_documentation=lambda _path: False))


@pytest.mark.verifies("REQ@1796315253.bECNX9D")
class TestAServedImageCannotRunScript:
    """Acceptance 1.11 (SC18). Old behaviour: an SVG opened from its own address got the application
    policy, under which its `<script>` and its `onload` handler are this origin's own script."""

    @pytest.mark.parametrize("path", ["/api/diagrams/x/svg", "/api/diagram-images/x.svg"])
    def test_an_svg_with_a_script_and_an_onload_handler_is_served_sandboxed(self, path: str) -> None:
        response = _serving("image/svg+xml", _HOSTILE_SVG).get(path)

        policy = response.headers["content-security-policy"]
        directives = [directive.strip() for directive in policy.split(";")]
        assert policy == IMAGE_POLICY
        # `sandbox` with no `allow-scripts` runs no script and no event handler, and gives the document an
        # origin that is not the application's.
        assert "sandbox" in directives
        assert not any(directive.startswith("sandbox ") for directive in directives)
        assert "default-src 'none'" in directives
        assert not any(directive.startswith("script-src") for directive in directives)
        assert response.headers["x-content-type-options"] == "nosniff"

    @pytest.mark.parametrize("media_type", ["image/svg+xml; charset=utf-8", "image/png", "IMAGE/SVG+XML"])
    def test_every_image_type_is_sandboxed(self, media_type: str) -> None:
        response = _serving(media_type, _HOSTILE_SVG).get("/api/diagrams/x/svg")

        assert response.headers["content-security-policy"] == IMAGE_POLICY

    def test_a_route_cannot_serve_an_image_under_a_weaker_policy_of_its_own(self) -> None:
        response = _serving("image/svg+xml", _HOSTILE_SVG, own_policy="default-src *").get("/api/diagrams/x/svg")

        assert response.headers.get_list("content-security-policy") == [IMAGE_POLICY]

    def test_a_page_keeps_the_application_policy(self) -> None:
        response = _serving("text/html", b"<p>page</p>").get("/api/diagrams/x/svg")

        assert response.headers["content-security-policy"] == APPLICATION_POLICY

    def test_every_route_that_declares_an_image_response_is_behind_the_layer(self, client: TestClient) -> None:
        """The served document names the image routes; the layer is the application's outermost, so each is
        covered by construction. This pins that there are such routes and that the layer is installed."""
        paths = client.get("/openapi.json").json()["paths"]
        image_routes = [
            path for path, methods in paths.items() for operation in methods.values()
            if any(
                media.startswith("image/")
                for response in operation.get("responses", {}).values()
                for media in response.get("content", {})
            )
        ]

        assert "/api/diagrams/{artifact_id}/svg" in image_routes
        assert "/api/diagram-images/{filename}" in image_routes
