from typing import Callable

from fastapi import HTTPException, Request

from antilogix.core.interfaces.auth import Principal


def require_principal(request: Request) -> Principal:
    """FastAPI dependency that returns the authenticated caller."""
    principal = getattr(request.state, "principal", None)
    if principal is None:
        raise HTTPException(status_code=401, detail="Not authenticated.")
    return principal


def require_roles(*roles: str) -> Callable:
    """FastAPI dependency that requires every listed role."""

    def _dependency(request: Request) -> Principal:
        principal = require_principal(request)
        missing = [role for role in roles if role not in principal.roles]
        if missing:
            raise HTTPException(status_code=403, detail="Missing required role.")
        return principal

    return _dependency
