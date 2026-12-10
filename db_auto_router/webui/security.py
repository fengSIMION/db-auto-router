# -*- coding: utf-8 -*-
"""Security helpers for the loopback-only DataPilot API."""
from __future__ import annotations

from urllib.parse import urlparse

from fastapi import FastAPI, Header, HTTPException, Request
from fastapi.responses import JSONResponse

MAX_REQUEST_BYTES = 1024 * 1024
TRUSTED_HOSTS = {"127.0.0.1", "localhost", "testserver"}


def create_app(token: str) -> FastAPI:
    app = FastAPI(title="DataPilot Local API")
    app.state.token = token

    @app.middleware("http")
    async def local_only(request: Request, call_next):
        host = request.headers.get("host", "").split(":")[0].lower()
        if host not in TRUSTED_HOSTS:
            return JSONResponse({"detail": "untrusted host"}, status_code=403)

        origin = request.headers.get("origin")
        if origin:
            origin_host = (urlparse(origin).hostname or "").lower()
            if origin_host not in TRUSTED_HOSTS:
                return JSONResponse({"detail": "untrusted origin"}, status_code=403)

        if request.url.path.startswith("/api/"):
            if request.headers.get("x-auth-token") != token:
                return JSONResponse({"detail": "unauthorized"}, status_code=401)
            content_length = request.headers.get("content-length")
            if content_length:
                try:
                    if int(content_length) > MAX_REQUEST_BYTES:
                        return JSONResponse({"detail": "request too large"}, status_code=413)
                except ValueError:
                    return JSONResponse({"detail": "invalid content length"}, status_code=400)

        response = await call_next(request)
        response.headers["Cache-Control"] = "no-store"
        return response

    return app


def require_token(app: FastAPI):
    expected = app.state.token

    def dependency(x_auth_token: str | None = Header(default=None)):
        if x_auth_token != expected:
            raise HTTPException(status_code=401, detail="unauthorized")

    return dependency
