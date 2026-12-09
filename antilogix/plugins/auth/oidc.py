import json
from typing import Any, Dict, List, Optional
from urllib.request import urlopen

import jwt
from jwt.algorithms import RSAAlgorithm

from antilogix.core.interfaces.auth import AuthError, AuthProvider, Principal
from antilogix.core.registry import PluginRegistry

OIDC_PROVIDER_NAMES = ("oidc", "oauth", "oauth2", "keycloak", "okta")


class OIDCAuthProvider(AuthProvider):
    """Validates bearer JWTs from any OpenID Connect issuer.

    Keycloak, Okta, Auth0, Azure AD, and generic OAuth2/OIDC servers all
    use this provider. Set ``issuer`` to the value that appears in the
    token ``iss`` claim. Optionally set ``jwks_url`` when discovery is
    not available; otherwise the provider reads
    ``{issuer}/.well-known/openid-configuration``.
    """

    def __init__(self, config: Optional[Dict[str, Any]] = None) -> None:
        super().__init__(config)
        self.issuer = self.config.get("issuer")
        self.audience = self.config.get("audience") or self.config.get("client_id")
        self.jwks_url = self.config.get("jwks_url")
        self.algorithms = self.config.get("algorithms") or ["RS256"]
        self._jwks: Dict[str, Any] = {}

        if not self.issuer and not self.jwks_url:
            raise ValueError("OIDC auth requires 'issuer' or 'jwks_url' in the auth config.")

    async def authenticate(self, request: Any) -> Principal:
        token = _bearer_token(request)
        if not token:
            raise AuthError("Missing bearer token.")

        try:
            claims = self._decode(token)
        except jwt.PyJWTError as exc:
            raise AuthError("Invalid token.") from exc

        return Principal(
            subject=str(claims.get("sub") or ""),
            provider=self.config.get("provider") or "oidc",
            claims=claims,
            roles=_roles_from_claims(claims),
        )

    def _decode(self, token: str) -> Dict[str, Any]:
        header = jwt.get_unverified_header(token)
        key = self._signing_key(header.get("kid"))
        options = {"verify_aud": self.audience is not None}
        return jwt.decode(
            token,
            key,
            algorithms=self.algorithms,
            audience=self.audience,
            issuer=self.issuer,
            options=options,
        )

    def _signing_key(self, kid: Optional[str]):
        jwks = self._load_jwks()
        keys = jwks.get("keys") or []
        selected = None
        for item in keys:
            if kid is None or item.get("kid") == kid:
                selected = item
                break
        if selected is None:
            raise AuthError("Signing key not found.")
        if selected.get("kty") == "RSA":
            return RSAAlgorithm.from_jwk(json.dumps(selected))
        raise AuthError("Unsupported signing key type.")

    def _load_jwks(self) -> Dict[str, Any]:
        if self._jwks:
            return self._jwks
        url = self.jwks_url or self._discover_jwks_url()
        self._jwks = _fetch_json(url)
        return self._jwks

    def _discover_jwks_url(self) -> str:
        document = _fetch_json(self.issuer.rstrip("/") + "/.well-known/openid-configuration")
        jwks_uri = document.get("jwks_uri")
        if not jwks_uri:
            raise AuthError("OIDC discovery document has no jwks_uri.")
        return jwks_uri


def register(registry: PluginRegistry) -> None:
    for name in OIDC_PROVIDER_NAMES:
        registry.register_auth(name, OIDCAuthProvider)


def _bearer_token(request: Any) -> str:
    header = request.headers.get("authorization", "")
    scheme, _, value = header.partition(" ")
    if scheme.lower() == "bearer" and value:
        return value.strip()
    return ""


def _roles_from_claims(claims: Dict[str, Any]) -> List[str]:
    roles: List[str] = []
    raw_roles = claims.get("roles") or []
    if isinstance(raw_roles, str):
        roles.append(raw_roles)
    else:
        roles.extend(str(role) for role in raw_roles)

    realm_roles = (claims.get("realm_access") or {}).get("roles") or []
    roles.extend(str(role) for role in realm_roles)

    groups = claims.get("groups") or []
    if isinstance(groups, str):
        roles.append(groups)
    else:
        roles.extend(str(group) for group in groups)
    return roles


def _fetch_json(url: str) -> Dict[str, Any]:
    with urlopen(url, timeout=10) as response:
        return json.loads(response.read().decode())
