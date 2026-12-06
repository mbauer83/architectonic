"""The OpenID Connect client: sending a browser to the identity provider, and reading what comes back.

Authlib does the protocol — discovery, the authorization request with PKCE and a nonce, the code
exchange, and the ID token's signature, issuer, audience, nonce and validity. This module gives it two
things and takes one:

* **Where a login attempt's state lives.** Authlib keeps the state, the nonce and the PKCE verifier in
  `request.session`. Here that is a dict held by this process for ten minutes and found again through a
  random, HttpOnly cookie — not a signed cookie, so there is no signing secret to manage and nothing of
  the attempt is in the browser's hands. A restart loses attempts in flight; the user clicks again.
* **A leeway that is stated**, and never more than the setting's ceiling.
* What it takes is the validated claims, as a `ProviderIdentity`. Tokens stay in this function: nothing
  the provider issued is stored or sent to the browser.

The attempt cookie is `SameSite=Lax`: the provider's redirect back is a cross-site navigation, which a
`Strict` cookie does not accompany.
"""

from __future__ import annotations

import re
import secrets
import threading
import time
from collections.abc import Mapping
from dataclasses import dataclass, field
from http.cookies import CookieError, SimpleCookie
from typing import Any

from authlib.integrations.base_client import OAuthError
from authlib.integrations.starlette_client import OAuth

from src.application.identity.single_sign_on import ProviderIdentity
from src.config.auth_settings import AuthSettings, Transport

#: How long a browser has to come back from the provider.
ATTEMPT_SECONDS = 600
#: Attempts held at once; beyond it the oldest go. Bounds what unauthenticated requests can make this hold.
_ATTEMPT_LIMIT = 2000
CALLBACK_PATH = "/api/access/sso/callback"
_NEXT_KEY = "next"


#: The browser's request, as the web framework hands it to a route. Named loosely on purpose: this module
#: reads its cookie header and gives Authlib a place for the attempt's state, and the web framework's own
#: types stay in the layers that serve HTTP.
Request = Any


class SignOnRefused(Exception):
    """The provider's answer was not accepted, or there is no attempt it answers. The message is for the
    log; the browser is told only that it did not work."""


def attempt_cookie_name(transport: Transport) -> str:
    return "__Host-arch_sso" if transport == "https" else "arch_sso"


def _attempt_cookie(transport: Transport, value: str, max_age: int) -> str:
    secure = "; Secure" if transport == "https" else ""
    return f"{attempt_cookie_name(transport)}={value}; Max-Age={max_age}; Path=/; HttpOnly; SameSite=Lax{secure}"


@dataclass
class _Attempt:
    started: float
    data: dict[str, Any] = field(default_factory=dict)


class LoginAttempts:
    """Attempts in flight, by the random id in the browser's attempt cookie."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._held: dict[str, _Attempt] = {}

    def begin(self) -> tuple[str, dict[str, Any]]:
        attempt_id, attempt = secrets.token_urlsafe(32), _Attempt(time.monotonic())
        with self._lock:
            self._drop_the_expired()
            while len(self._held) >= _ATTEMPT_LIMIT:
                self._held.pop(next(iter(self._held)))
            self._held[attempt_id] = attempt
        return attempt_id, attempt.data

    def take(self, attempt_id: str | None) -> dict[str, Any] | None:
        """The attempt's state, once: an answer from the provider is accepted for it a single time."""
        with self._lock:
            self._drop_the_expired()
            attempt = self._held.pop(attempt_id, None) if attempt_id else None
        return attempt.data if attempt is not None else None

    def _drop_the_expired(self) -> None:
        oldest = time.monotonic() - ATTEMPT_SECONDS
        for attempt_id in [held for held, attempt in self._held.items() if attempt.started < oldest]:
            del self._held[attempt_id]


#: What a path of this deployment never holds: a backslash, whitespace, a control character. A browser drops a
#: tab or a line break from an address before following it, so `/\t/host` would become `//host`.
_FOREIGN = re.compile(r"[\\\s\x00-\x1f\x7f-\x9f\ufeff]")


def safe_next(path: str | None) -> str:
    """Where to go after the login: a path of this deployment, or its start page.

    One leading `/` and nothing foreign — the rule the GUI holds its own return path to (`returnPath.ts`),
    over the same cases (`tests/fixtures/return_paths.json`)."""
    if not path or not path.startswith("/") or path.startswith("//") or _FOREIGN.search(path):
        return "/"
    return path


def _texts(value: object) -> frozenset[str]:
    if isinstance(value, str):
        return frozenset({value})
    if isinstance(value, list | tuple):
        return frozenset(item for item in value if isinstance(item, str))
    return frozenset()


def unmet_sign_in_method(claims: Mapping[str, object], *, acr: frozenset[str], amr: frozenset[str]) -> str | None:
    """Why an ID token does not show the way of signing in the deployment requires, or None where it does.

    A provider reports how the user signed in as `acr` (one context class) and `amr` (a list of methods). With
    `auth.oidc_required_acr` the token's `acr` must be one of those named; with `auth.oidc_required_amr` its
    `amr` must list at least one of those named. A token that leaves the claim out does not show it.
    """
    if acr and claims.get("acr") not in acr:
        return f"the ID token's acr {claims.get('acr')!r} is none of auth.oidc_required_acr {sorted(acr)}"
    if amr and not _texts(claims.get("amr")) & amr:
        return f"the ID token's amr {claims.get('amr')!r} lists none of auth.oidc_required_amr {sorted(amr)}"
    return None


class SingleSignOn:
    """One identity provider, as this deployment is registered with it."""

    def __init__(
        self, settings: AuthSettings, *, client_secret: str | None, http: dict[str, Any] | None = None,
    ) -> None:
        if settings.oidc_issuer is None or settings.oidc_client_id is None or settings.public_origin is None:
            raise ValueError("single sign-on needs auth.oidc_issuer, auth.oidc_client_id and auth.public_origin")
        self.issuer = settings.oidc_issuer
        self.label = settings.oidc_label
        self._transport: Transport = settings.transport
        self._leeway = settings.oidc_leeway_seconds
        self._groups_claim = settings.oidc_groups_claim
        self._required_acr = frozenset(settings.oidc_required_acr)
        self._required_amr = frozenset(settings.oidc_required_amr)
        self._redirect_uri = f"{settings.public_origin}{CALLBACK_PATH}"
        self._attempts = LoginAttempts()
        registered = OAuth().register(
            name="provider",
            client_id=settings.oidc_client_id,
            client_secret=client_secret,
            server_metadata_url=f"{self.issuer}/.well-known/openid-configuration",
            client_kwargs={
                "scope": " ".join(settings.oidc_scopes),
                "code_challenge_method": "S256",
                # A client with no secret is a public client: PKCE is what binds the code to this attempt.
                **({} if client_secret else {"token_endpoint_auth_method": "none"}),
                "timeout": 10.0,
                **(http or {}),
            },
        )
        if registered is None:
            raise ValueError("the identity provider could not be registered")
        self._provider: Any = registered

    async def begin(self, request: Request, next_path: str | None) -> tuple[str, str]:
        """Where to send the browser, and the `Set-Cookie` that lets it finish the attempt."""
        attempt_id, state = self._attempts.begin()
        state[_NEXT_KEY] = safe_next(next_path)
        request.scope["session"] = state
        try:
            # Asking for the context classes lets a provider step the user up rather than answer with a token
            # this deployment then refuses.
            asked = {"acr_values": " ".join(sorted(self._required_acr))} if self._required_acr else {}
            redirect = await self._provider.authorize_redirect(request, self._redirect_uri, **asked)
        except Exception as unreachable:  # noqa: BLE001 - whatever the provider's discovery fails with
            self._attempts.take(attempt_id)
            raise SignOnRefused(f"the identity provider could not be reached: {unreachable}") from unreachable
        return redirect.headers["location"], _attempt_cookie(self._transport, attempt_id, ATTEMPT_SECONDS)

    def forget_cookie(self) -> str:
        return _attempt_cookie(self._transport, "", 0)

    async def finish(self, request: Request) -> tuple[ProviderIdentity, str]:
        """Who the provider says came back, and where they were going. Raises `SignOnRefused`."""
        state = self._attempts.take(self._attempt_id_of(request))
        if state is None:
            raise SignOnRefused("the answer belongs to no login attempt of this browser")
        request.scope["session"] = state
        try:
            token = await self._provider.authorize_access_token(request, leeway=self._leeway)
        except OAuthError as refused:
            raise SignOnRefused(f"{refused.error}: {refused.description}") from refused
        except Exception as failed:  # noqa: BLE001 - a failed exchange or an ID token that does not validate
            raise SignOnRefused(f"{type(failed).__name__}: {failed}") from failed
        claims = token.get("userinfo")
        if not claims or not claims.get("sub"):
            raise SignOnRefused("the provider returned no ID token")
        if str(claims.get("iss", "")).rstrip("/") != self.issuer:
            raise SignOnRefused(f"the ID token is from {claims.get('iss')!r}, not from {self.issuer!r}")
        if unmet := unmet_sign_in_method(claims, acr=self._required_acr, amr=self._required_amr):
            raise SignOnRefused(unmet)
        return (
            ProviderIdentity(
                issuer=self.issuer,
                subject=str(claims["sub"]),
                username=claims.get("preferred_username") or None,
                email=claims.get("email") or None,
                name=claims.get("name") or None,
                groups=_texts(claims.get(self._groups_claim)),
            ),
            str(state.get(_NEXT_KEY) or "/"),
        )

    def _attempt_id_of(self, request: Request) -> str | None:
        try:
            morsel = SimpleCookie(request.headers.get("cookie") or "").get(attempt_cookie_name(self._transport))
        except CookieError:
            return None
        return morsel.value or None if morsel is not None else None

    async def clock_offset_seconds(self) -> float | None:
        """This server's clock minus the provider's, from the `Date` of its discovery answer; None where
        the provider cannot be reached or sends no date."""
        from email.utils import parsedate_to_datetime  # noqa: PLC0415

        try:
            async with self._provider._get_oauth_client() as client:  # noqa: SLF001 - Authlib's own client, as configured
                answer = await client.request(
                    "GET", f"{self.issuer}/.well-known/openid-configuration", withhold_token=True,
                )
            return time.time() - parsedate_to_datetime(answer.headers["date"]).timestamp()
        except Exception:  # noqa: BLE001 - unreachable, or no usable Date header
            return None
