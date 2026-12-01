"""CSRF validation for state-changing requests. Must sit inside SessionMiddleware
(add CSRF *before* Session in add_middleware order so Session is outermost)."""
from __future__ import annotations
from urllib.parse import parse_qs

from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse, PlainTextResponse

from .session_security import ensure_csrf, validate_csrf

EXEMPT_PATHS = {"/login", "/healthz"}


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        if request.method in ("GET", "HEAD", "OPTIONS"):
            return await call_next(request)
        path = request.url.path
        if path in EXEMPT_PATHS or path.startswith("/static"):
            return await call_next(request)

        body = await request.body()

        async def receive():
            return {"type": "http.request", "body": body, "more_body": False}

        request = Request(request.scope, receive)

        token = request.headers.get("X-CSRF-Token") or request.headers.get("x-csrf-token")
        if not token:
            ctype = request.headers.get("content-type") or ""
            if "application/x-www-form-urlencoded" in ctype:
                try:
                    form = parse_qs(body.decode("utf-8", errors="replace"))
                    vals = form.get("csrf_token") or form.get("csrf") or []
                    token = vals[0] if vals else None
                except Exception:
                    token = None
            elif "multipart/form-data" in ctype:
                # extract csrf_token field without full multipart parse
                try:
                    text = body.decode("utf-8", errors="replace")
                    marker = 'name="csrf_token"'
                    i = text.find(marker)
                    if i >= 0:
                        # value follows after headers/blank line within part
                        part = text[i:i + 400]
                        # after name="csrf_token" ... \r\n\r\n VALUE \r\n
                        j = part.find("\r\n\r\n")
                        if j < 0:
                            j = part.find("\n\n")
                        if j >= 0:
                            rest = part[j:].lstrip("\r\n")
                            token = rest.split("\r\n", 1)[0].split("\n", 1)[0].strip()
                except Exception:
                    token = None

        session = request.session
        ensure_csrf(session)
        if not validate_csrf(session, token):
            return HTMLResponse(
                "<h1>403 CSRF validation failed</h1><p>Reload the page and try again.</p>",
                status_code=403,
            )
        return await call_next(request)
