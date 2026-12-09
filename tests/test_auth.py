import json

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import rsa
from fastapi import Depends, FastAPI
from fastapi.testclient import TestClient
from jwt.algorithms import RSAAlgorithm

from antilogix.auth.loader import build_auth
from antilogix.core.interfaces.auth import Principal
from antilogix.http.auth_middleware import AntilogixAuthMiddleware
from antilogix.http.deps import require_principal, require_roles
from antilogix.plugins.auth.api_key import APIKeyAuthProvider
from antilogix.plugins.auth.oidc import OIDCAuthProvider


class _Request:
    def __init__(self, headers):
        self.headers = {key.lower(): value for key, value in headers.items()}


def _app(provider, public_paths=None):
    app = FastAPI()
    app.add_middleware(
        AntilogixAuthMiddleware,
        provider=provider,
        public_paths=public_paths or ["/health"],
    )

    @app.get("/health")
    def health():
        return {"ok": True}

    @app.get("/private")
    def private(principal: Principal = Depends(require_principal)):
        return {"subject": principal.subject, "roles": principal.roles}

    @app.get("/admin")
    def admin(principal: Principal = Depends(require_roles("admin"))):
        return {"subject": principal.subject}

    return app


def test_auth_disabled_by_default():
    provider = build_auth({"auth": {"enabled": False}})
    assert provider is None


def test_custom_provider_module_is_loaded():
    provider = build_auth({
        "auth": {"enabled": True, "provider": "custom", "module": "tests.custom_auth"}
    })
    assert provider is not None


def test_api_key_accepts_configured_key_and_rejects_others():
    provider = APIKeyAuthProvider({"api_keys": ["secret-key"], "provider": "api_key"})
    client = TestClient(_app(provider))

    assert client.get("/health").status_code == 200
    assert client.get("/private").status_code == 401
    denied = client.get("/private", headers={"X-API-Key": "wrong"})
    assert denied.status_code == 401
    allowed = client.get("/private", headers={"X-API-Key": "secret-key"})
    assert allowed.status_code == 200
    assert allowed.json()["subject"] == "api-key"


def test_oidc_validates_bearer_token_and_roles():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "test-key"

    token = jwt.encode(
        {
            "sub": "user-1",
            "iss": "https://issuer.example/realms/demo",
            "aud": "antilogix",
            "realm_access": {"roles": ["admin"]},
        },
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )

    provider = OIDCAuthProvider({
        "provider": "keycloak",
        "issuer": "https://issuer.example/realms/demo",
        "audience": "antilogix",
    })
    provider._jwks = {"keys": [jwk]}

    client = TestClient(_app(provider))
    missing = client.get("/private")
    assert missing.status_code == 401

    response = client.get("/private", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 200
    assert response.json()["subject"] == "user-1"
    assert "admin" in response.json()["roles"]

    admin = client.get("/admin", headers={"Authorization": f"Bearer {token}"})
    assert admin.status_code == 200


def test_oidc_rejects_wrong_audience():
    private_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    jwk = json.loads(RSAAlgorithm.to_jwk(private_key.public_key()))
    jwk["kid"] = "test-key"
    token = jwt.encode(
        {"sub": "user-1", "iss": "https://issuer.example", "aud": "other-app"},
        private_key,
        algorithm="RS256",
        headers={"kid": "test-key"},
    )
    provider = OIDCAuthProvider({
        "issuer": "https://issuer.example",
        "audience": "antilogix",
    })
    provider._jwks = {"keys": [jwk]}

    client = TestClient(_app(provider))
    response = client.get("/private", headers={"Authorization": f"Bearer {token}"})
    assert response.status_code == 401


def test_oidc_requires_issuer_or_jwks():
    with pytest.raises(ValueError):
        OIDCAuthProvider({})
