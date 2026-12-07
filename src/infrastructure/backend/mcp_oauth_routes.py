"""The addresses of the MCP authorization server, mounted on the backend where the deployment serves one.

The endpoints are the MCP SDK's (`mcp.server.auth.routes`); this module mounts them at the deployment's
origin and states the two metadata documents an MCP client starts from:

* `/.well-known/oauth-protected-resource/mcp/<mount>` (RFC 9728) for each MCP mount: the resource, the
  authorization server that issues tokens for it — this deployment — and the scopes the mount needs;
* `/.well-known/oauth-authorization-server` (RFC 8414): the SDK's document, with what it does not state by
  itself — public clients, client metadata documents, and the `iss` response parameter.

None of these addresses is under a protected prefix: an OAuth client reaches them before it has a token,
and each authenticates what it needs to by the protocol's own means (the client, the code, the verifier).
They are the deployment's all the same, and `is_an_oauth_address` says so for whatever holds the
deployment's addresses to a rule: where it may be reached from, how much it reads, how often it answers.
"""

from __future__ import annotations

from typing import Any

from mcp.server.auth.handlers.metadata import MetadataHandler, ProtectedResourceMetadataHandler
from mcp.server.auth.routes import build_metadata, cors_middleware, create_auth_routes
from mcp.server.auth.settings import ClientRegistrationOptions, RevocationOptions
from mcp.shared.auth import OAuthMetadata, ProtectedResourceMetadata
from pydantic import AnyHttpUrl
from starlette.requests import Request
from starlette.responses import Response
from starlette.routing import Route

from src.application.identity.oauth_grants import SCOPE_READ, SCOPES
from src.infrastructure.identity.mcp_oauth import MOUNT_SCOPES, McpAuthorizationServer

_METADATA_PATH = "/.well-known/oauth-authorization-server"

#: Where the authorization server answers, and where its metadata and the mounts' are described.
OAUTH_ENDPOINTS: frozenset[str] = frozenset({"/authorize", "/token", "/register", "/revoke"})
#: The endpoints that are steps of signing in — a client registered, an authorization asked for, a token
#: exchanged — and so counted when nobody asks them (`backend.limits_before_sign_in`). A revocation is not one:
#: it ends a grant and holds nothing.
OAUTH_SIGN_IN_ENDPOINTS: frozenset[str] = frozenset({"/authorize", "/token", "/register"})
_DESCRIBED_UNDER = ("/.well-known/oauth-authorization-server", "/.well-known/oauth-protected-resource")
#: The largest body any of them reads: a registration, a token request, a revocation are a few hundred bytes.
OAUTH_MAX_BODY_BYTES = 64 * 1024


def is_an_oauth_address(path: str) -> bool:
    """Whether `path` is one of the authorization server's addresses."""
    return path in OAUTH_ENDPOINTS or any(
        path == described or path.startswith(f"{described}/") for described in _DESCRIBED_UNDER
    )


def oauth_routes(server: McpAuthorizationServer) -> list[Route]:
    """Every route of the authorization server and of the mounts' resource metadata."""
    issuer = AnyHttpUrl(server.issuer)
    # Without dynamic registration, `/register` is not mounted and the metadata names no registration endpoint.
    registration = ClientRegistrationOptions(
        enabled=server.admission.dynamic_registration, valid_scopes=list(SCOPES), default_scopes=[SCOPE_READ],
    )
    revocation = RevocationOptions(enabled=True)
    # The issuer is compared as a string (RFC 8414, RFC 9207): what the document states must be exactly what
    # `iss` carries in an authorization response, so it is stated from the same text, with no slash added.
    metadata = OAuthMetadata.model_validate({
        **build_metadata(issuer, None, registration, revocation).model_dump(mode="json", exclude_none=True),
        "issuer": server.issuer,
        "token_endpoint_auth_methods_supported": ["none", "client_secret_post", "client_secret_basic"],
        "client_id_metadata_document_supported": True,
        "authorization_response_iss_parameter_supported": True,
    })
    routes: list[Any] = [
        route for route in create_auth_routes(
            server, issuer, client_registration_options=registration, revocation_options=revocation,
        )
        if route.path != _METADATA_PATH
    ]
    routes.append(Route(
        _METADATA_PATH, endpoint=cors_middleware(MetadataHandler(metadata).handle, ["GET", "OPTIONS"]),
        methods=["GET", "OPTIONS"],
    ))
    for mount, scopes in MOUNT_SCOPES.items():
        routes.append(Route(
            f"/.well-known/oauth-protected-resource{mount}",
            endpoint=cors_middleware(_described(server, mount, scopes, None).handle, ["GET", "OPTIONS"]),
            methods=["GET", "OPTIONS"],
        ))
        # The same mount under an engagement is a resource of its own (RFC 9728 puts the resource's path
        # after the well-known one). The document is made for whichever name the address carries: it
        # says nothing a client could not derive, and so does not say which engagements are served.
        routes.append(Route(
            f"/.well-known/oauth-protected-resource/e/{{engagement:str}}{mount}",
            endpoint=cors_middleware(_under_an_engagement(server, mount, scopes), ["GET", "OPTIONS"]),
            methods=["GET", "OPTIONS"],
        ))
    return routes


def _described(
    server: McpAuthorizationServer, mount: str, scopes: tuple[str, ...], engagement: str | None,
) -> ProtectedResourceMetadataHandler:
    return ProtectedResourceMetadataHandler(ProtectedResourceMetadata.model_validate({
        "resource": server.resource(mount, engagement), "authorization_servers": [server.issuer],
        "scopes_supported": list(scopes), "bearer_methods_supported": ["header"],
    }))


def _under_an_engagement(server: McpAuthorizationServer, mount: str, scopes: tuple[str, ...]) -> Any:
    async def handle(request: Request) -> Response:
        engagement = str(request.path_params["engagement"])
        if not server.is_a_resource(server.resource(mount, engagement)):
            return Response(status_code=404)
        return await _described(server, mount, scopes, engagement).handle(request)

    return handle
