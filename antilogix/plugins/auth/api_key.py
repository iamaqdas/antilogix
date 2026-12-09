import hmac
import os
from typing import Any, List

from antilogix.core.interfaces.auth import AuthError, AuthProvider, Principal
from antilogix.core.registry import PluginRegistry


class APIKeyAuthProvider(AuthProvider):
    """Compares a static API key from a header.

    Keys come from ``auth.api_keys`` or the ``ANTILOGIX_API_KEY``
    environment variable (comma-separated). The default header is
    ``X-API-Key``. An ``Authorization: Bearer`` value is also accepted.
    """

    async def authenticate(self, request: Any) -> Principal:
        provided = self._presented_key(request)
        if not provided:
            raise AuthError("Missing API key.")

        expected = self._expected_keys()
        if not expected:
            raise AuthError("No API keys are configured.")

        for key in expected:
            if hmac.compare_digest(provided, key):
                return Principal(subject="api-key", provider="api_key", roles=["api"])
        raise AuthError("Invalid API key.")

    def _presented_key(self, request: Any) -> str:
        header_name = self.config.get("header", "X-API-Key")
        value = request.headers.get(header_name, "")
        if value:
            return value.strip()
        authorization = request.headers.get("authorization", "")
        scheme, _, token = authorization.partition(" ")
        if scheme.lower() == "bearer":
            return token.strip()
        return ""

    def _expected_keys(self) -> List[str]:
        configured = self.config.get("api_keys") or []
        if isinstance(configured, str):
            configured = [configured]
        keys = [str(key) for key in configured if key]
        env_keys = os.getenv("ANTILOGIX_API_KEY", "")
        keys.extend(part.strip() for part in env_keys.split(",") if part.strip())
        return keys


def register(registry: PluginRegistry) -> None:
    registry.register_auth("api_key", APIKeyAuthProvider)
