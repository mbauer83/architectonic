"""An OpenID Connect provider for tests: discovery, keys and the token endpoint, answered in-process.

It stands where a real provider stands for the client under test — behind the HTTP client Authlib uses —
so the client's own discovery, code exchange and ID-token validation run unchanged. The browser's visit to
the provider's login page is the one step played by the test: `authorize` reads the authorization request
the deployment redirected to and answers it as the provider would after the user logged in there.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import dataclass, field
from email.utils import formatdate
from functools import cache
from typing import Any
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx2 as httpx
from joserfc import jwt
from joserfc.jwk import RSAKey

ISSUER = "https://login.test/realms/main"
CLIENT_ID = "architectonic"
CLIENT_SECRET = "the-clients-secret"


@cache
def _signing_key() -> RSAKey:
    return RSAKey.generate_key(2048, parameters={"kid": "test-key", "use": "sig", "alg": "RS256"})


@dataclass
class TestProvider:
    __test__ = False  # not a test class, whatever its name starts with

    issuer: str = ISSUER
    #: The provider cannot be reached: every request to it fails to connect.
    down: bool = False
    #: Seconds this provider's clock is ahead of the server's, as its `Date` header says.
    clock_ahead: float = 0.0
    token_requests: list[dict[str, str]] = field(default_factory=list)
    _codes: dict[str, dict[str, Any]] = field(default_factory=dict)

    # -- the provider's side of the browser's visit ----------------------------------------------

    def authorize(
        self, location: str, *, subject: str = "sub-ada", expired_for: float = 0.0, audience: str | None = None,
        issuer: str | None = None, nonce: str | None = None, **claims: object,
    ) -> str:
        """Answer the authorization request at `location` for a user who logged in at the provider, and
        return the address the provider redirects the browser back to."""
        asked = {name: values[0] for name, values in parse_qs(urlsplit(location).query).items()}
        assert location.startswith(f"{self.issuer}/authorize"), location
        assert asked["response_type"] == "code" and asked["code_challenge_method"] == "S256", asked
        code = secrets.token_urlsafe(16)
        now = time.time()
        self._codes[code] = {
            "challenge": asked["code_challenge"],
            "redirect_uri": asked["redirect_uri"],
            "claims": {
                "iss": issuer or self.issuer, "aud": audience or asked["client_id"], "sub": subject,
                "nonce": nonce or asked["nonce"],
                # `expired_for` seconds ago, after the five minutes a provider typically gives.
                "iat": int(now - expired_for - 300), "exp": int(now - expired_for),
                **claims,
            } if expired_for else {
                "iss": issuer or self.issuer, "aud": audience or asked["client_id"], "sub": subject,
                "nonce": nonce or asked["nonce"], "iat": int(now), "exp": int(now + 300), **claims,
            },
        }
        return f"{urlsplit(asked['redirect_uri']).path}?{urlencode({'code': code, 'state': asked['state']})}"

    # -- the provider's HTTP endpoints, as the client's HTTP library reaches them ----------------

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self._answer)

    def _answer(self, request: httpx.Request) -> httpx.Response:
        if self.down:
            raise httpx.ConnectError("the identity provider is down", request=request)
        date = {"Date": formatdate(time.time() + self.clock_ahead, usegmt=True)}
        path = request.url.path
        if path.endswith("/.well-known/openid-configuration"):
            return httpx.Response(200, headers=date, json={
                "issuer": self.issuer,
                "authorization_endpoint": f"{self.issuer}/authorize",
                "token_endpoint": f"{self.issuer}/token",
                "jwks_uri": f"{self.issuer}/keys",
                "response_types_supported": ["code"],
                "subject_types_supported": ["public"],
                "id_token_signing_alg_values_supported": ["RS256"],
                "code_challenge_methods_supported": ["S256"],
            })
        if path.endswith("/keys"):
            return httpx.Response(200, headers=date, json={"keys": [_signing_key().as_dict(private=False)]})
        if path.endswith("/token"):
            return self._token(request, date)
        return httpx.Response(404, headers=date)

    def _token(self, request: httpx.Request, date: dict[str, str]) -> httpx.Response:
        form = {name: values[0] for name, values in parse_qs(request.content.decode()).items()}
        self.token_requests.append(form)
        issued = self._codes.pop(form.get("code", ""), None)
        verifier = form.get("code_verifier", "")
        challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
        if issued is None or challenge != issued["challenge"] or form.get("redirect_uri") != issued["redirect_uri"]:
            return httpx.Response(400, headers=date, json={"error": "invalid_grant"})
        id_token = jwt.encode({"alg": "RS256", "kid": "test-key"}, issued["claims"], _signing_key())
        return httpx.Response(200, headers=date, json={
            "access_token": secrets.token_urlsafe(16), "token_type": "Bearer", "expires_in": 300,
            "id_token": id_token,
        })


def as_json(response: Any) -> Any:
    return json.loads(response.content)
