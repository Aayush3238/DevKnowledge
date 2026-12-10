"""Double-submit CSRF protection for cookie-authenticated state changes."""

from __future__ import annotations

import hmac
from typing import cast

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from devknowledge.config import Settings
from devknowledge.security.tokens import new_csrf_token
from devknowledge.shared.errors import envelope

MUTATING_METHODS = {"POST", "PUT", "PATCH", "DELETE"}
EXEMPT_PATHS = {"/auth/csrf", "/webhooks/github"}


def install_csrf_middleware(app: FastAPI) -> None:
    @app.middleware("http")
    async def csrf(request: Request, call_next):  # type: ignore[no-untyped-def]
        settings = cast(Settings, request.app.state.settings)
        if request.method in MUTATING_METHODS and request.url.path not in EXEMPT_PATHS:
            cookie = request.cookies.get(settings.csrf_cookie_name)
            header = request.headers.get(settings.csrf_header_name)
            if not cookie or not header or not hmac.compare_digest(cookie, header):
                return JSONResponse(
                    status_code=403,
                    content=envelope("CSRF_FAILED", "CSRF token missing or invalid."),
                )

        response = await call_next(request)
        already_set = any(
            settings.csrf_cookie_name in value for value in response.headers.getlist("set-cookie")
        )
        if not already_set and settings.csrf_cookie_name not in request.cookies:
            token = new_csrf_token()
            response.set_cookie(
                key=settings.csrf_cookie_name,
                value=token,
                httponly=False,
                secure=settings.is_production,
                samesite="lax",
                path="/",
            )
        return response
