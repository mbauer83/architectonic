"""Conditional GET for reads that are a pure function of the read model.

A body derived only from the indexed model and the request URL cannot change while the
model's generation does not. That is exactly what an ETag expresses, and the read model
already publishes one — ``ReadModelVersion.etag``, bumped on every index generation. Serving
it lets a client that already holds the current answer be told so, instead of the server
re-deriving, re-validating and re-serializing a response the client will discard.

That matters most where many clients poll the same small set of URLs, which is the shape of
this product's load: a GUI refreshing its lists, and agents re-reading the same entities.
Measured on this repository, the application work behind a list is ~0.25 ms while the served
request costs ~15 ms; a 304 skips essentially all of the difference.

Applied to the whole application rather than per handler so it reaches every model-derived read
at once and cannot be forgotten by the next one added.

**No answer before the decision.** A ``304`` says "what you hold is still the answer", which is an
answer: to someone whose access has been taken away it confirms that the content has not changed,
and it used to be given before anything asked whether they may read at all. So the two halves are
in two places. Whether the client's tag is current is decided by `answer_not_modified`, a
dependency that runs after the enforcement dependency — a refused request never reaches it. The
middleware only stamps the tag on the ``200`` it sees going out.

**The tag is bound to who asked.** It covers the caller's scope-mask version beside the model's
generation and the URL: the engagement, the principal, the credential's ceiling, the policy set's
activation and the identity store's state. A tag one principal was given is no tag for another,
and a tag from before a change of access is no tag after it.

**Only model-derived operations may opt in.** A response that also depends on git state, the
confidential store, or the clock is not a function of the model generation, so an ETag
derived from it would be a promise the server cannot keep — a stale 304 is invisible to the
client and indistinguishable from correct data.

Which operations qualify is decided in the route-policy manifest (``conditional_read="etag"``),
not here. This module used to hold its own exact-string list, and an exact string cannot express
`/api/entities/{artifact_id}` at all — nor survive a rename, which dropped the ETag silently.
"""

from __future__ import annotations

import hashlib
import re
from collections.abc import Awaitable, Callable
from typing import Any

from fastapi import FastAPI
from starlette.requests import Request
from starlette.responses import Response

from src.application.read_model_purity import dependence_of_rest_template
from src.application.read_models import ReadDependence
from src.domain.identity.principal import LOCAL_OWNER
from src.infrastructure.rest.dependencies import access_dependency, principal_of
from src.infrastructure.rest.route_policy import SERVED_CONDITIONAL_READ_TEMPLATES, template_matcher

#: Route templates whose body is a pure function of the indexed model and the URL, compiled once.
#:
#: **Templates, not exact paths.** It was exact-string membership, and identity has moved into the
#: path: `/api/entities/{artifact_id}` cannot be listed as a literal, and renaming a listed path
#: silently dropped its ETag with nothing failing. The set comes from the route-policy manifest,
#: which is where cache eligibility is decided, so the registry is no longer a second copy of that
#: decision that someone has to remember to edit.
#:
#: Eligibility remains an **allowlist**, never a denylist: a new endpoint is uncached until someone
#: establishes that its body is a function of the model generation. The manifest's docstrings record
#: the deliberate exclusions — viewpoint definitions live outside the index and are reloaded per
#: request; schemata are repo data outside the indexed artifact set; anything under `/api/sync/` or
#: `/api/assurance/` moves with git state or the confidential store, independently of the model.
#:
#: Each carries **what its body depends on**, which is the purity table's to say and decides which of
#: the read model's validators answers for it. Nearly all depend on the model alone. An entity's page
#: also lists the scratchpads that reference the entity, and a search returns scratchpads themselves;
#: a scratchpad save does not move the model's generation, so those two were told `304` over a body
#: that had changed.
_CACHEABLE_TEMPLATES: tuple[tuple[re.Pattern[str], ReadDependence], ...] = tuple(
    (template_matcher(template), dependence_of_rest_template(template))
    for template in sorted(SERVED_CONDITIONAL_READ_TEMPLATES)
)


def _is_cacheable(path: str) -> bool:
    return _dependence_of(path) is not None


def _dependence_of(path: str) -> ReadDependence | None:
    """What the read at *path* depends on, or None when it is not a conditional read at all."""
    return next((dependence for pattern, dependence in _CACHEABLE_TEMPLATES if pattern.match(path)), None)


def _entity_tag(model_etag: str, mask_version: str, request: Request) -> str:
    """Model generation, the caller's mask version and the exact URL — same model, same reader and same
    question, same answer."""
    digest = hashlib.blake2b(
        f"{model_etag}\n{mask_version}\n{request.url.path}?{request.url.query}".encode(), digest_size=16
    ).hexdigest()
    return f'W/"{digest}"'


def _current_validator(dependence: ReadDependence) -> str | None:
    """The read model's tag for a body with this dependence, or None when no repository is
    initialized yet."""
    from src.infrastructure.rest.routers import state as s  # noqa: PLC0415

    try:
        return s.get_repo().read_model_version().validator(dependence)
    except Exception:  # noqa: BLE001 — never let caching break a request
        return None


class NotModified(Exception):
    """The client already holds the current answer. Raised only after the request was permitted."""

    def __init__(self, tag: str) -> None:
        self.tag = tag
        super().__init__(tag)


def not_modified_response(_request: Request, unchanged: Exception) -> Response:
    # No body, and deliberately no re-derivation: the client already holds this answer.
    assert isinstance(unchanged, NotModified)
    return Response(status_code=304, headers={"ETag": unchanged.tag, "Cache-Control": "no-cache"})


_TAG_KEY = "conditional_read_tag"


def answer_not_modified(request: Request) -> None:
    """For a conditional read: work out the current tag, and end the request with ``304`` if the client
    presented it. Installed after the enforcement dependency, so it runs only for a permitted request."""
    dependence = _dependence_of(request.url.path) if request.method == "GET" else None
    if dependence is None:
        return
    access = access_dependency(request)
    # A backend without accounts admits nobody by name: its one reader is the local owner.
    principal = principal_of(request) or (None if access.settings.required else LOCAL_OWNER)
    model_etag = _current_validator(dependence)
    if principal is None or model_etag is None:
        return
    tag = _entity_tag(model_etag, access.mask_of(principal).key.version, request)
    request.scope[_TAG_KEY] = tag
    if request.headers.get("if-none-match") == tag:
        raise NotModified(tag)


def install_conditional_reads(app: FastAPI) -> None:
    """The half of a conditional read that is not a dependency: the tag on the way out, and the `304`
    `answer_not_modified` asks for. The dependency itself is the application's to order."""
    app.middleware("http")(conditional_read_middleware)
    app.add_exception_handler(NotModified, not_modified_response)


async def conditional_read_middleware(
    request: Request, call_next: Callable[[Request], Awaitable[Any]]
) -> Any:
    """Stamp the tag `answer_not_modified` worked out on the ``200`` going out."""
    response = await call_next(request)
    tag = request.scope.get(_TAG_KEY)
    if tag is not None and response.status_code == 200:
        response.headers["ETag"] = tag
        # `no-cache` means "revalidate", not "do not store": the client keeps the body and
        # asks whether it is still current, which is the exchange this whole mechanism is for.
        response.headers["Cache-Control"] = "no-cache"
    return response
