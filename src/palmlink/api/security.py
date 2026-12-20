"""Authentication, rate limiting and hardening headers."""

from __future__ import annotations

import hmac
import time
from collections import deque

from fastapi import HTTPException, Request, status
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import Response
from starlette.types import ASGIApp

from ..config import Settings


def extract_token(request: Request) -> str | None:
    header = request.headers.get("authorization", "")
    if header.lower().startswith("bearer "):
        return header[7:].strip()
    token = request.query_params.get("token")
    return token.strip() if token else None


def token_matches(supplied: str | None, expected: str) -> bool:
    if not supplied:
        return False
    return hmac.compare_digest(supplied.encode("utf-8"), expected.encode("utf-8"))


async def require_token(request: Request) -> None:
    settings: Settings = request.app.state.ctx.settings
    if not token_matches(extract_token(request), settings.token):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid API token. Open PalmLink with the URL printed by the "
            "server, or paste the token from your config directory.",
            headers={"WWW-Authenticate": "Bearer"},
        )


class RateLimitMiddleware(BaseHTTPMiddleware):
    """Cheap per-client request cap to protect the phone from runaway clients."""

    def __init__(self, app: ASGIApp, limit: int = 120, window: float = 1.0) -> None:
        super().__init__(app)
        self.limit = limit
        self.window = window
        self._hits: dict[str, deque[float]] = {}

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not request.url.path.startswith("/api/"):
            return await call_next(request)
        client = request.client.host if request.client else "unknown"
        now = time.monotonic()
        bucket = self._hits.setdefault(client, deque())
        while bucket and now - bucket[0] > self.window:
            bucket.popleft()
        if len(bucket) >= self.limit:
            return Response(
                content='{"error":"rate_limited","message":"Too many requests."}',
                status_code=429,
                media_type="application/json",
            )
        bucket.append(now)
        return await call_next(request)


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """Apply a strict, self-contained content security policy."""

    CSP = (
        "default-src 'self'; "
        "img-src 'self' blob: data:; "
        "style-src 'self' 'unsafe-inline'; "
        "script-src 'self'; "
        "connect-src 'self' ws: wss:; "
        "font-src 'self' data:; "
        "object-src 'none'; "
        "base-uri 'none'; "
        "form-action 'none'; "
        "frame-ancestors 'none'"
    )

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "no-referrer")
        response.headers.setdefault("Content-Security-Policy", self.CSP)
        response.headers.setdefault(
            "Permissions-Policy", "geolocation=(), microphone=(), camera=()"
        )
        if request.url.path.startswith("/api/"):
            response.headers.setdefault("Cache-Control", "no-store")
        elif not response.headers.get("Cache-Control"):
            # Revalidate the app shell so an upgrade never serves a stale script.
            response.headers["Cache-Control"] = "no-cache"
        return response


class LocalOnlyMiddleware(BaseHTTPMiddleware):
    """Refuse non-loopback clients unless the operator opted in explicitly."""

    LOOPBACK = frozenset({"127.0.0.1", "::1", "localhost", "testclient"})

    def __init__(self, app: ASGIApp, settings: Settings) -> None:
        super().__init__(app)
        self.settings = settings

    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        if not self.settings.allow_remote:
            client = request.client.host if request.client else ""
            if client and client not in self.LOOPBACK:
                return Response(
                    content='{"error":"remote_access_disabled","message":"PalmLink only accepts '
                    'local connections. Start it with --allow-remote to change this."}',
                    status_code=403,
                    media_type="application/json",
                )
        return await call_next(request)
