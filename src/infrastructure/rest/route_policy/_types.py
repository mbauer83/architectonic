"""Row type and vocabulary for the REST route-policy manifest.

The manifest is the *enforceable* form of the addressing decision: one row per REST
operation this backend serves, carrying the classifications that the router decorator
cannot express and that several independent registries would otherwise each restate —
authorization identity, cache policy, conditional-read eligibility, client/proxy timeout
class, and the response contract.

Why a row type rather than a dict-of-tuples: every field below is a closed vocabulary, and
the invariants that make the fitness functions non-tautological (identity parameters are
*declared* and *appear in the template*; an action segment belongs only to an operation row)
are checkable at construction. A malformed row therefore fails at import, not in the one
test that happens to look at it.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from src.application.operations import CATALOG, Operation
from src.application.response_contract import ITEM, ResponseContract

#: What the operation addresses. Load-bearing for the addressing fitness functions:
#: ``detail``/``subresource`` rows must carry identity in the path, ``collection``/``catalog``
#: rows must carry none, and only ``operation`` rows may end in an action segment.
ResourceKind = Literal[
    "collection",  # addresses a set: list reads and creates
    "detail",  # addresses exactly one resource by its identity
    "subresource",  # addresses a named part or relation of one identified resource
    "operation",  # a command; the final segment names an action, not a stored thing
    "singleton",  # one addressable resource of which there is exactly one, so it has no id
    "catalog",  # a vocabulary or aggregate with no repository identity to address
    "stream",  # a long-lived event stream
]

#: Kinds that address no single identified resource, so may declare no identity parameter.
_IDENTITY_FREE_KINDS = frozenset({"collection", "singleton", "catalog", "stream"})

#: Which policy domain a write belongs to. ``repository`` writes are gated by
#: ``REST_MUTATION_MANIFEST`` + ``authorized_write``; ``assurance`` writes are gated by the
#: confidential store's own unlock/capability checks; ``process`` writes change what the running
#: process may do (a held credential) and nothing a repository holds; ``identity`` writes change the
#: identity store (a session, a token, an account) and no repository; ``deployment`` writes change which
#: repositories the deployment serves — attaching, detaching and upgrading an engagement — writing a
#: repository's files and history as the machine account outside the write queue, beside the access
#: store's record of it; ``none`` covers reads *and* the write-shaped operations (previews, plans, query
#: execution) that mutate nothing.
MutationDomain = Literal["repository", "assurance", "process", "identity", "deployment", "none"]

#: Who may make the request at all, before any other policy. `none`: whoever the backend admits — the
#: local user in a single-user backend, an authenticated principal where accounts are served.
#: `local_operator`: only a local operator request (`routers._operator_gate.require_local_operator`), which
#: the route declares. `public`: reachable without a principal, as logging in must be.
Gate = Literal["none", "local_operator", "public"]

#: ``Cache-Control`` this operation's responses carry — success **and** error alike.
#: Independent of ``ConditionalRead``: a confidential response is ``no-store`` precisely
#: because it is ineligible for revalidation, and conflating the two would strip it.
CacheDirective = Literal["no-store", "no-cache", "private", "public"]

#: Whether the operation participates in ETag revalidation. ``etag`` is an allowlist entry
#: claiming the body is a pure function of the indexed model generation and the URL.
ConditionalRead = Literal["none", "etag"]

#: Named timeout class, consumed by the HTTP client and verified against the dev proxy.
#: ``derived-graph`` covers long-running derivation from the model — graph traversal,
#: viewpoint execution and diagram rendering; ``streaming`` never times out.
TimeoutClass = Literal["default", "derived-graph", "streaming"]

#: The largest request body an operation reads when its row names no lower bound. Generous, because a
#: diagram write may carry icons of its own, each up to 1 MB and base64-encoded; its purpose is to stop
#: a body no operation could want from being read into memory at all.
DEFAULT_MAX_BODY_BYTES = 16 * 1024 * 1024

#: What kind of success body an operation has — and deliberately *not* which DTO carries it.
#:
#: The column used to name the DTO. That conflated two different jobs: policy the manifest is the
#: right owner of (where identity goes, what may be cached, what budget applies) with a *pointer* to a
#: shape defined in ``contracts/``. A pointer to a class that does not exist is not a decision, it is
#: a work item with a filename — and 82 of these rows were exactly that, which is why every second
#: response-contract slice ended in "the name is wrong about the shape, please adjudicate". Three of
#: them genuinely were: one name covered four unrelated sync outcomes, another a read envelope plus
#: two write receipts.
#:
#: The DTO's identity belongs where the DTO is defined, and ``response_model=X`` on the handler is
#: already that declaration. What the manifest usefully says is the *kind*: whether there is a typed
#: JSON body at all. The fitness function then asks the served document whether a ``typed`` operation
#: serves a named closed component — non-tautological, and with no name to disagree with.
TYPED = "typed"
BODYLESS = "bodyless"
MEDIA = "media"
STREAM = "stream"
RESPONSE_KINDS = frozenset({TYPED, BODYLESS, MEDIA, STREAM})

MUTATION_METHODS = frozenset({"POST", "PUT", "PATCH", "DELETE"})
_METHODS = MUTATION_METHODS | {"GET"}

_PATH_PARAM_RE = re.compile(r"\{([A-Za-z_][A-Za-z0-9_]*)\}")


class RoutePolicyError(ValueError):
    """A manifest row that cannot be a valid policy statement."""


@dataclass(frozen=True, slots=True)
class RouteRow:
    """One REST operation's canonical address and the policies keyed off it."""

    method: str
    template: str
    resource_kind: ResourceKind
    operation_id: str
    response_kind: str
    identity_parameters: tuple[str, ...] = ()
    mutation_domain: MutationDomain = "none"
    gate: Gate = "none"
    cache_directive: CacheDirective = "no-store"
    conditional_read: ConditionalRead = "none"
    timeout_class: TimeoutClass = "default"
    #: The largest request body this operation reads, in bytes; None takes `DEFAULT_MAX_BODY_BYTES`.
    #: Set lower where the body is bounded by what the operation does with it, as an upload is.
    max_body_bytes: int | None = None
    #: How large a success body may be: its response class and any budget override. Declared on every
    #: row that reads — a GET, and a write-shaped operation that mutates nothing — and on no stream,
    #: which has no one body to measure. A write that mutates answers its receipt, an `item`, unless
    #: it says otherwise.
    response: ResponseContract | None = None
    #: Whether this operation is a step of signing in — a login, a password reset asked for or redeemed, a
    #: single sign-on started or completed — and so counted per client address and over every address when
    #: nobody asks it (`backend.limits_before_sign_in`). Only a `public` operation can be one; a public read
    #: that costs nothing, as the access state the login page reads on every load, is not.
    sign_in: bool = False

    def __post_init__(self) -> None:
        if self.method not in _METHODS:
            raise RoutePolicyError(f"{self.operation_id}: unsupported method {self.method!r}")
        if not self.template.startswith("/"):
            raise RoutePolicyError(f"{self.operation_id}: template must be absolute")
        declared = set(self.identity_parameters)
        in_template = set(_PATH_PARAM_RE.findall(self.template))
        if declared != in_template:
            raise RoutePolicyError(
                f"{self.operation_id}: identity_parameters {sorted(declared)} do not match the "
                f"path parameters {sorted(in_template)} of {self.template!r}"
            )
        if self.resource_kind in ("detail", "subresource") and not declared:
            raise RoutePolicyError(
                f"{self.operation_id}: a {self.resource_kind} row addresses one resource, so its "
                "identity must be a path parameter"
            )
        if self.resource_kind in _IDENTITY_FREE_KINDS and declared:
            raise RoutePolicyError(
                f"{self.operation_id}: a {self.resource_kind} row addresses no single resource, "
                f"yet declares identity {sorted(declared)}"
            )
        if self.sign_in and self.gate != "public":
            raise RoutePolicyError(f"{self.operation_id}: only a public operation can be a step of signing in")
        if self.mutation_domain != "none" and self.method not in MUTATION_METHODS:
            raise RoutePolicyError(f"{self.operation_id}: a GET may not declare a mutation domain")
        if (
            self.conditional_read == "etag"
            and self.cache_directive not in ("no-cache", "private", "public")
        ):
            raise RoutePolicyError(
                f"{self.operation_id}: an ETag promises revalidation, which {self.cache_directive!r} "
                "forbids"
            )
        if self.conditional_read == "etag" and self.method != "GET":
            raise RoutePolicyError(f"{self.operation_id}: only a GET may carry an ETag")
        if self.response_kind not in RESPONSE_KINDS:
            raise RoutePolicyError(
                f"{self.operation_id}: response_kind must be one of {sorted(RESPONSE_KINDS)}, "
                f"not {self.response_kind!r}"
            )
        self._check_response()

    def _check_response(self) -> None:
        if self.response_kind == STREAM:
            if self.response is not None:
                raise RoutePolicyError(f"{self.operation_id}: a stream has no one body to budget")
            return
        if self.response is None and (self.method == "GET" or self.mutation_domain == "none"):
            raise RoutePolicyError(
                f"{self.operation_id}: a read declares its response class (item, page, catalog or export)"
            )
        if self.response_kind == MEDIA and self.response is not None and self.response.response_class != "export":
            raise RoutePolicyError(
                f"{self.operation_id}: a media answer is an export, not {self.response.response_class}"
            )

    @property
    def response_contract(self) -> ResponseContract | None:
        """What a success body may be: the declared contract, a receipt for a write that declares
        none, and nothing for a stream."""
        if self.response_kind == STREAM:
            return None
        return self.response if self.response is not None else ITEM

    @property
    def operation(self) -> Operation:
        return CATALOG.by_id[self.operation_id]

    @property
    def key(self) -> tuple[str, str]:
        """The ``(METHOD, template)`` pair every path-keyed registry is keyed by."""
        return (self.method, self.template)

    @property
    def is_write_shaped(self) -> bool:
        return self.method in MUTATION_METHODS

    @property
    def literal_segments(self) -> tuple[str, ...]:
        """Path segments that are not identity parameters, below ``/api``."""
        return tuple(
            segment
            for segment in self.template.split("/")
            if segment and not _PATH_PARAM_RE.fullmatch(segment)
        )


def path_parameters(template: str) -> tuple[str, ...]:
    """The path-parameter names of a route template, in order of appearance."""
    return tuple(_PATH_PARAM_RE.findall(template))
