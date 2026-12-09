from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any, Dict, List


class AuthError(Exception):
    """Raised when a request cannot be authenticated."""


@dataclass
class Principal:
    """Authenticated caller attached to the request."""

    subject: str
    provider: str
    claims: Dict[str, Any] = field(default_factory=dict)
    roles: List[str] = field(default_factory=list)


class AuthProvider(ABC):
    """Replaceable authentication provider.

    Built-in names cover generic OIDC (Keycloak, Okta, Auth0, Azure AD)
    and static API keys. A project can register its own provider by
    exposing ``register(registry)`` and pointing ``auth.module`` at it.
    """

    def __init__(self, config: Dict[str, Any] | None = None) -> None:
        self.config = config or {}

    @abstractmethod
    async def authenticate(self, request: Any) -> Principal:
        """Return the caller, or raise AuthError."""
