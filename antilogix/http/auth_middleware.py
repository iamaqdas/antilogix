from typing import Iterable, Optional

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import JSONResponse

from antilogix.core.interfaces.auth import AuthError, AuthProvider


class AntilogixAuthMiddleware(BaseHTTPMiddleware):
    """Authenticates requests and stores a Principal on ``request.state``."""

    def __init__(
        self,
        app,
        provider: AuthProvider,
        public_paths: Optional[Iterable[str]] = None,
    ) -> None:
        super().__init__(app)
        self.provider = provider
        self.public_paths = list(public_paths or [])

    async def dispatch(self, request: Request, call_next):
        if _is_public(request.url.path, self.public_paths):
            return await call_next(request)

        try:
            request.state.principal = await self.provider.authenticate(request)
        except AuthError as exc:
            return JSONResponse(status_code=401, content={"detail": str(exc)})

        return await call_next(request)


def _is_public(path: str, public_paths: Iterable[str]) -> bool:
    for public in public_paths:
        if not public:
            continue
        normalized = public.rstrip("/") or "/"
        if path == normalized or path.startswith(normalized + "/"):
            return True
    return False
