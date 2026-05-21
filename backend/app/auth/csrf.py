"""Synchronizer-token CSRF middleware.

Safe methods (GET/HEAD/OPTIONS): issue a CSRF cookie if not already set.
Unsafe methods (POST/PUT/PATCH/DELETE): require cookie + matching X-CSRF-Token header.
"""

import secrets

from fastapi.responses import JSONResponse
from starlette.middleware.base import BaseHTTPMiddleware
from starlette.requests import Request
from starlette.responses import Response

from app.core.settings import get_settings

CSRF_COOKIE_NAME = "clinlit_csrf"
CSRF_HEADER_NAME = "X-CSRF-Token"
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})


class CSRFMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        if request.method in SAFE_METHODS:
            response = await call_next(request)
            if CSRF_COOKIE_NAME not in request.cookies:
                token = secrets.token_urlsafe(32)
                response.set_cookie(
                    CSRF_COOKIE_NAME,
                    token,
                    httponly=False,  # JS reads it to echo in X-CSRF-Token header
                    secure=get_settings().environment == "production",
                    samesite="lax",
                    max_age=60 * 60 * 24 * 7,
                )
            return response

        cookie_token = request.cookies.get(CSRF_COOKIE_NAME)
        header_token = request.headers.get(CSRF_HEADER_NAME)
        if (
            not cookie_token
            or not header_token
            or not secrets.compare_digest(cookie_token, header_token)
        ):
            return JSONResponse(
                status_code=403,
                content={"detail": "CSRF token missing or invalid"},
            )
        return await call_next(request)
