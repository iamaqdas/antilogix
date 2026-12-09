# Authentication

Authentication is optional and off by default. When you enable it, every HTTP route requires a credential except the public paths you list.

Keycloak, Okta, Auth0, Azure AD, and any other OAuth 2.0 / OpenID Connect server use the same built-in provider. The only values that change are the issuer and audience from that product.

## OpenID Connect (Keycloak, Okta, OAuth)

```yaml
auth:
  enabled: true
  provider: keycloak   # also: oidc, oauth, oauth2, okta
  issuer: "https://keycloak.example.com/realms/myrealm"
  audience: "antilogix"
  public_paths:
    - /health
    - /docs
    - /openapi.json
    - /dashboard
```

`issuer` must match the `iss` claim in tokens from that server. Okta looks the same with a different issuer, for example `https://dev-123456.okta.com/oauth2/default`, and `provider: okta`.

Clients send `Authorization: Bearer <access_token>`. Antilogix loads the provider's signing keys from `{issuer}/.well-known/openid-configuration` unless you set `jwks_url` yourself.

Keycloak realm roles (`realm_access.roles`), a `roles` claim, and Okta `groups` are copied onto the caller so routes can check them.

```python
from fastapi import APIRouter, Depends
from antilogix.http.deps import require_principal, require_roles

router = APIRouter()

@router.get("/me")
async def me(principal = Depends(require_principal)):
    return {"subject": principal.subject, "roles": principal.roles}

@router.get("/admin")
async def admin(principal = Depends(require_roles("admin"))):
    return {"subject": principal.subject}
```

## API keys

```yaml
auth:
  enabled: true
  provider: api_key
  header: X-API-Key
```

Put the accepted keys in `ANTILOGIX_API_KEY` (comma-separated) or in `auth.api_keys`. A bearer token is accepted as well as the configured header.

## Your own provider

Implement `AuthProvider` and expose `register(registry)`. Point `auth.module` at that module and `auth.provider` at the name you register.

```python
from antilogix.core.interfaces.auth import AuthError, AuthProvider, Principal

class AcmeAuth(AuthProvider):
    async def authenticate(self, request) -> Principal:
        token = request.headers.get("x-acme-token", "")
        if token != self.config.get("token"):
            raise AuthError("Invalid token.")
        return Principal(subject="acme-user", provider="acme")

def register(registry):
    registry.register_auth("acme", AcmeAuth)
```

```yaml
auth:
  enabled: true
  provider: acme
  module: app.auth.acme
  token: "from-your-secret-store"
```
